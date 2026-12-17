#!/usr/bin/env python3
"""Local bot-free AI meeting capture, transcription, and Obsidian note generator."""

from __future__ import annotations

import datetime
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

# Defaults can be overridden via environment variables (or baked in by the Nix wrapper)
VAULT_DIR = Path(
    os.environ.get("MEETING_NOTE_VAULT", os.path.expanduser("~/Documents/Obsidian/Myron"))
)
MEETINGS_SUBDIR = os.environ.get("MEETING_NOTE_SUBDIR", "Meetings")
OLLAMA_MODEL = os.environ.get("MEETING_NOTE_MODEL", "qwen2.5:3b")
OLLAMA_URL = os.environ.get("MEETING_NOTE_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
WHISPER_MODEL = os.environ.get("MEETING_NOTE_WHISPER_MODEL", "")

MAX_DURATION_SEC = int(os.environ.get("MEETING_NOTE_MAX_DURATION", "10800"))  # 3 hours
REMINDER_INTERVAL_SEC = int(os.environ.get("MEETING_NOTE_REMINDER_INTERVAL", "1800"))  # 30 min
SILENCE_TIMEOUT_SEC = int(os.environ.get("MEETING_NOTE_SILENCE_TIMEOUT", "600"))  # 10 min
SILENCE_NOISE_DB = os.environ.get("MEETING_NOTE_SILENCE_NOISE", "-40dB")
WHISPER_THREADS = int(
    os.environ.get(
        "MEETING_NOTE_THREADS",
        str(min(6, max(1, (os.cpu_count() or 4) // 2))),
    )
)

FFMPEG_BIN = os.environ.get("MEETING_NOTE_FFMPEG", "ffmpeg")
WHISPER_BIN = os.environ.get("MEETING_NOTE_WHISPER", "whisper-cli")
WPCTL_BIN = os.environ.get("MEETING_NOTE_WPCTL", "wpctl")
NOTIFY_BIN = os.environ.get("MEETING_NOTE_NOTIFY", "notify-send")
NICE_BIN = os.environ.get("MEETING_NOTE_NICE", "nice")
IONICE_BIN = os.environ.get("MEETING_NOTE_IONICE", "ionice")

RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "meeting-note"
STATE_FILE = RUNTIME_DIR / "state.json"
LOCK_FILE = RUNTIME_DIR / "lock"
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))) / "meeting-note"
SESSIONS_DIR = CACHE_DIR / "sessions"

BLANK_PATTERNS = re.compile(
    r"^(\s*\[?(blank_audio|silence|inaudible|music|applause|laughter|no speech|noise)\]?\s*"
    r"|\s*\((blank audio|silence|inaudible|music|applause|laughter|no speech|noise)\)\s*"
    r"|[\s.,!?\-_*]+)$",
    re.IGNORECASE,
)


def notify(title: str, body: str, urgency: str = "normal", icon: str = "audio-input-microphone") -> None:
    try:
        subprocess.run(
            [NOTIFY_BIN, "-a", "Meeting Note", "-u", urgency, "-i", icon, title, body],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=5,
        )
    except Exception:
        pass


def fmt_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    if minutes > 0:
        return f"{minutes}m {secs}s" if minutes < 5 else f"{minutes}m"
    return f"{secs}s"


def fmt_timestamp(ms: int) -> str:
    total_sec = max(0, ms // 1000)
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[/\\:*?\"<>|\n\r\t]+", " ", name).strip()
    cleaned = re.sub(r"\s+", "-", cleaned)
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "", cleaned)
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-._")
    return cleaned[:80] or "Meeting"


def yaml_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return f'"{escaped}"'


def is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    cmdline_path = Path(f"/proc/{pid}/cmdline")
    if cmdline_path.exists():
        try:
            cmdline = cmdline_path.read_bytes().decode("utf-8", errors="ignore")
            return "meeting-note" in cmdline or "python" in cmdline
        except OSError:
            return True
    return True


def read_state() -> dict | None:
    if not STATE_FILE.exists():
        return None
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        STATE_FILE.unlink(missing_ok=True)
        return None
    pid = int(data.get("worker_pid", 0))
    if not is_pid_running(pid):
        STATE_FILE.unlink(missing_ok=True)
        return None
    return data


def write_state(data: dict) -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)


def clear_state_if_owner(pid: int) -> None:
    try:
        if STATE_FILE.exists():
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if int(data.get("worker_pid", 0)) == pid:
                STATE_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def inspect_wpctl_node(target: str) -> tuple[str, str]:
    proc = subprocess.run(
        [WPCTL_BIN, "inspect", target],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"wpctl inspect {target} failed: {proc.stderr.strip()}")
    name_match = re.search(r'node\.name\s*=\s*"([^"]+)"', proc.stdout)
    desc_match = re.search(r'node\.description\s*=\s*"([^"]+)"', proc.stdout)
    if not name_match:
        raise RuntimeError(f"Could not determine node.name for {target}")
    node_name = name_match.group(1)
    node_desc = desc_match.group(1) if desc_match else node_name
    return node_name, node_desc


def get_audio_devices() -> tuple[str, str, str, str]:
    sink_name, sink_desc = inspect_wpctl_node("@DEFAULT_AUDIO_SINK@")
    src_name, src_desc = inspect_wpctl_node("@DEFAULT_AUDIO_SOURCE@")
    return src_name, src_desc, f"{sink_name}.monitor", sink_desc


def trim_wav(wav_path: Path, keep_seconds: float, log_fn) -> None:
    if not wav_path.exists() or wav_path.stat().st_size <= 44 or keep_seconds <= 1:
        return
    trimmed = wav_path.with_suffix(".trimmed.wav")
    proc = subprocess.run(
        [
            FFMPEG_BIN,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(wav_path),
            "-t",
            f"{keep_seconds:.2f}",
            "-c",
            "copy",
            str(trimmed),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and trimmed.exists() and trimmed.stat().st_size > 44:
        trimmed.replace(wav_path)
    else:
        trimmed.unlink(missing_ok=True)
        log_fn(f"Trim failed for {wav_path.name}: {proc.stderr.strip()}")


def run_whisper(wav_path: Path, out_prefix: Path, log_fn) -> list[dict]:
    if not wav_path.exists() or wav_path.stat().st_size <= 44:
        return []
    cmd = [
        NICE_BIN,
        "-n",
        "19",
        IONICE_BIN,
        "-c",
        "3",
        WHISPER_BIN,
        "-m",
        WHISPER_MODEL,
        "-f",
        str(wav_path),
        "-oj",
        "-of",
        str(out_prefix),
        "-t",
        str(WHISPER_THREADS),
        "-ng",
        "-sns",
        "-np",
    ]
    log_fn(f"Running whisper on {wav_path.name} ({WHISPER_THREADS} threads)...")
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        log_fn(f"whisper-cli failed on {wav_path.name}: {proc.stderr.strip()}")
        raise RuntimeError(f"whisper-cli exited with {proc.returncode} on {wav_path.name}")
    json_path = Path(f"{out_prefix}.json")
    if not json_path.exists():
        return []
    data = json.loads(json_path.read_text(encoding="utf-8"))
    return data.get("transcription", [])


def build_merged_transcript(mic_segments: list[dict], sys_segments: list[dict]) -> str:
    combined: list[tuple[int, int, str, str]] = []
    for speaker, segments in (("You", mic_segments), ("Remote", sys_segments)):
        for seg in segments:
            text = re.sub(r"\s+", " ", str(seg.get("text", ""))).strip()
            if not text or BLANK_PATTERNS.match(text):
                continue
            offsets = seg.get("offsets") or {}
            start_ms = int(offsets.get("from", 0))
            end_ms = int(offsets.get("to", start_ms))
            combined.append((start_ms, end_ms, speaker, text))

    combined.sort(key=lambda item: (item[0], 0 if item[2] == "You" else 1))

    merged: list[list] = []
    for start_ms, end_ms, speaker, text in combined:
        if merged and merged[-1][2] == speaker and (start_ms - merged[-1][1]) <= 5000:
            merged[-1][1] = max(merged[-1][1], end_ms)
            merged[-1][3] = f"{merged[-1][3]} {text}"
        else:
            merged.append([start_ms, end_ms, speaker, text])

    lines = [
        f"[{fmt_timestamp(start_ms)}] **{speaker}:** {text}"
        for start_ms, _end_ms, speaker, text in merged
    ]
    return "\n".join(lines)


def ollama_generate(prompt: str, num_ctx: int = 16384, timeout: int = 1800) -> str:
    payload = json.dumps(
        {
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "keep_alive": 0,
            "options": {
                "num_ctx": num_ctx,
                "temperature": 0.2,
            },
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "error" in data:
        raise RuntimeError(f"Ollama error: {data['error']}")
    return str(data.get("response", "")).strip()


def split_transcript_chunks(transcript: str, max_chars: int = 32000) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for line in transcript.splitlines():
        line_len = len(line) + 1
        if current and current_len + line_len > max_chars:
            chunks.append("\n".join(current))
            current = [line]
            current_len = line_len
        else:
            current.append(line)
            current_len += line_len
    if current:
        chunks.append("\n".join(current))
    return chunks


def summarize_transcript(transcript: str, explicit_topic: str | None, log_fn) -> tuple[str, str]:
    source_text = transcript
    if len(transcript) > 40000:
        chunks = split_transcript_chunks(transcript, max_chars=32000)
        log_fn(f"Transcript is long ({len(transcript)} chars); summarizing in {len(chunks)} chunks...")
        chunk_notes: list[str] = []
        for idx, chunk in enumerate(chunks, start=1):
            chunk_prompt = (
                f"You are summarizing part {idx} of {len(chunks)} of a meeting transcript.\n"
                "Extract all key discussion points, decisions made, and concrete action items with owners.\n"
                "Be concise, factual, and do not invent information.\n\n"
                f"Transcript segment {idx}/{len(chunks)}:\n{chunk}"
            )
            chunk_notes.append(f"### Part {idx}\n{ollama_generate(chunk_prompt)}")
        source_text = "\n\n".join(chunk_notes)

    title_instruction = (
        ""
        if explicit_topic
        else (
            "First, on line 1 ONLY, output a short 3-6 word meeting title in this exact format:\n"
            "TITLE: <concise descriptive title>\n"
            "Then leave a blank line and produce the Markdown sections below.\n\n"
        )
    )

    prompt = (
        "You are an executive assistant creating concise, accurate meeting notes for an Obsidian vault.\n"
        "The transcript uses **You:** for the local user and **Remote:** for other meeting participants.\n"
        "Only include facts, decisions, and action items grounded in the transcript. Never invent details.\n\n"
        f"{title_instruction}"
        "Produce ONLY the Markdown body (no YAML frontmatter, no surrounding code fences) with these exact sections:\n"
        "## Executive Summary\n"
        "(2-4 concise bullet points)\n\n"
        "## Key Decisions\n"
        "(Bullet list, or 'None recorded.')\n\n"
        "## Action Items\n"
        "(Markdown checkboxes formatted as '- [ ] Owner: Task #meeting', or 'None recorded.')\n\n"
        "## Discussion Notes\n"
        "(Brief, structured summary grouped by topic)\n\n"
        f"Transcript:\n{source_text}"
    )

    log_fn(f"Generating Obsidian note with Ollama ({OLLAMA_MODEL})...")
    raw_output = ollama_generate(prompt)

    topic = explicit_topic or "Meeting"
    body = raw_output

    if not explicit_topic:
        lines = raw_output.splitlines()
        for i, line in enumerate(lines[:5]):
            m = re.match(r"^\s*(?:#\s*)?TITLE\s*:\s*(.+?)\s*$", line, re.IGNORECASE)
            if m:
                candidate = m.group(1).strip().strip("\"'#*`")
                if candidate:
                    topic = candidate
                body = "\n".join(lines[i + 1 :]).lstrip()
                break

    # Strip accidental YAML frontmatter or fenced code blocks if the model added them
    body = re.sub(r"^```(?:markdown|md)?\s*\n", "", body)
    body = re.sub(r"\n```\s*$", "", body).strip()

    return topic, body


def write_obsidian_note(
    session_started: datetime.datetime,
    duration_sec: float,
    topic: str,
    summary: str,
    transcript: str,
    stop_reason: str,
) -> Path:
    meetings_dir = VAULT_DIR / MEETINGS_SUBDIR
    meetings_dir.mkdir(parents=True, exist_ok=True)

    date_iso = session_started.strftime("%Y-%m-%d")
    started_str = session_started.strftime("%Y-%m-%d %H:%M")
    timestamp_prefix = session_started.strftime("%Y-%m-%d_%H-%M")
    safe_topic = sanitize_filename(topic)
    daily_note_path = session_started.strftime("DailyNotes/%Y/%m-%B/%Y-%m-%d-%A")
    duration_str = fmt_duration(duration_sec)

    output_md = meetings_dir / f"{timestamp_prefix}_{safe_topic}.md"
    counter = 2
    while output_md.exists():
        output_md = meetings_dir / f"{timestamp_prefix}_{safe_topic}_{counter}.md"
        counter += 1

    stop_note = ""
    if stop_reason == "silence":
        stop_note = " | **Stopped:** Auto-stopped after silence"
    elif stop_reason == "max_duration":
        stop_note = " | **Stopped:** Reached 3h safety cap"

    content = (
        "---\n"
        f"date: {date_iso}\n"
        f"started: {yaml_quote(started_str)}\n"
        f"duration: {yaml_quote(duration_str)}\n"
        "type: meeting\n"
        f"topic: {yaml_quote(topic)}\n"
        f"daily_note: {yaml_quote(f'[[{daily_note_path}|{date_iso}]]')}\n"
        "tags:\n"
        "  - meeting\n"
        "  - ai-summary\n"
        "---\n\n"
        f"# {topic} ({date_iso})\n\n"
        f"> **Date:** [[{daily_note_path}|{date_iso}]] | **Duration:** {duration_str}{stop_note}\n\n"
        f"{summary}\n\n"
        "---\n\n"
        "<details>\n"
        "<summary>Raw Transcript</summary>\n\n"
        f"{transcript}\n\n"
        "</details>\n"
    )

    output_md.write_text(content, encoding="utf-8")
    return output_md


def process_session(session_dir: Path, topic_override: str | None = None) -> int:
    log_path = session_dir / "worker.log"

    def log(msg: str) -> None:
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{stamp}] {msg}\n"
        with log_path.open("a", encoding="utf-8") as f:
            f.write(line)
        print(line, end="", flush=True)

    meta_path = session_dir / "meta.json"
    meta: dict = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            meta = {}

    explicit_topic = topic_override or meta.get("topic") or None
    started_ts = float(meta.get("started_at", time.time()))
    session_started = datetime.datetime.fromtimestamp(started_ts)
    duration_sec = float(meta.get("duration_sec", 0.0))
    stop_reason = str(meta.get("stop_reason", "manual"))

    mic_wav = session_dir / "mic.wav"
    sys_wav = session_dir / "sys.wav"

    if (not mic_wav.exists() or mic_wav.stat().st_size <= 44) and (
        not sys_wav.exists() or sys_wav.stat().st_size <= 44
    ):
        log("Error: No audio data captured.")
        notify(
            "Meeting Note Failed",
            f"No audio was recorded. Session kept at:\n{session_dir}",
            urgency="critical",
        )
        return 1

    try:
        mic_segments = run_whisper(mic_wav, session_dir / "mic", log)
        sys_segments = run_whisper(sys_wav, session_dir / "sys", log)
    except Exception as exc:
        log(f"Transcription error: {exc}")
        notify(
            "Meeting Transcription Failed",
            f"{exc}\nAudio preserved at:\n{session_dir}",
            urgency="critical",
        )
        return 1

    transcript = build_merged_transcript(mic_segments, sys_segments)
    (session_dir / "transcript.txt").write_text(transcript, encoding="utf-8")

    if not transcript.strip():
        log("No speech detected in either channel; skipping note creation.")
        notify("Meeting Note Skipped", "No speech detected in recording.")
        shutil.rmtree(session_dir, ignore_errors=True)
        return 0

    summary_ok = True
    try:
        final_topic, summary = summarize_transcript(transcript, explicit_topic, log)
    except Exception as exc:
        summary_ok = False
        final_topic = explicit_topic or "Meeting"
        log(f"Summarization failed: {exc}")
        summary = (
            f"> [!warning] Automatic AI summary failed (`{exc}`).\n"
            f"> The full transcript is preserved below. Retry summarization with:\n"
            f"> `meeting-note process {session_dir}`"
        )

    output_md = write_obsidian_note(
        session_started=session_started,
        duration_sec=duration_sec,
        topic=final_topic,
        summary=summary,
        transcript=transcript,
        stop_reason=stop_reason,
    )

    rel_display = f"{MEETINGS_SUBDIR}/{output_md.name}"
    if summary_ok:
        log(f"Saved meeting note to {output_md}")
        shutil.rmtree(session_dir, ignore_errors=True)
        notify("Meeting Note Saved", f"Saved to Obsidian:\n{rel_display}")
        return 0

    log(f"Saved transcript-only note to {output_md}; keeping {session_dir} for retry.")
    notify(
        "Meeting Transcript Saved (Summary Failed)",
        f"Saved transcript to {rel_display}.\nAudio kept at {session_dir} to retry.",
        urgency="critical",
    )
    return 1


def record_worker(session_dir: Path) -> int:
    log_path = session_dir / "worker.log"
    meta_path = session_dir / "meta.json"

    def log(msg: str) -> None:
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with log_path.open("a", encoding="utf-8") as f:
            f.write(f"[{stamp}] {msg}\n")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    mic_source = meta["mic_source"]
    monitor_source = meta["monitor_source"]
    explicit_topic = meta.get("topic") or None
    started_at = time.time()
    meta["started_at"] = started_at
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    mic_wav = session_dir / "mic.wav"
    sys_wav = session_dir / "sys.wav"

    filter_graph = (
        "[0:a]aresample=16000,aformat=sample_fmts=s16:channel_layouts=mono,asplit=2[mic_out][mic_mon];"
        "[1:a]aresample=16000,aformat=sample_fmts=s16:channel_layouts=mono,asplit=2[sys_out][sys_mon];"
        "[mic_mon][sys_mon]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0,"
        f"silencedetect=noise={SILENCE_NOISE_DB}:d={SILENCE_TIMEOUT_SEC}[mon]"
    )

    ffmpeg_cmd = [
        FFMPEG_BIN,
        "-y",
        "-hide_banner",
        "-loglevel",
        "info",
        "-t",
        str(MAX_DURATION_SEC),
        "-f",
        "pulse",
        "-i",
        mic_source,
        "-t",
        str(MAX_DURATION_SEC),
        "-f",
        "pulse",
        "-i",
        monitor_source,
        "-filter_complex",
        filter_graph,
        "-map",
        "[mic_out]",
        "-c:a",
        "pcm_s16le",
        str(mic_wav),
        "-map",
        "[sys_out]",
        "-c:a",
        "pcm_s16le",
        str(sys_wav),
        "-map",
        "[mon]",
        "-f",
        "null",
        "-",
    ]

    log(f"Starting capture: mic={mic_source} monitor={monitor_source}")
    proc = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    # Confirm ffmpeg didn't fail immediately on startup
    time.sleep(0.5)
    if proc.poll() is not None:
        err_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        log(f"ffmpeg exited early ({proc.returncode}): {err_out}")
        notify(
            "Meeting Recording Failed",
            f"Could not start audio capture.\nSee log: {log_path}",
            urgency="critical",
        )
        return 1

    write_state(
        {
            "worker_pid": os.getpid(),
            "ffmpeg_pid": proc.pid,
            "session_dir": str(session_dir),
            "topic": explicit_topic,
            "started_at": started_at,
            "mic_source": mic_source,
            "monitor_source": monitor_source,
            "log_file": str(log_path),
        }
    )

    topic_label = f"Topic: {explicit_topic}\n" if explicit_topic else ""
    notify(
        "Meeting Recording Started",
        f"{topic_label}Capturing mic + system audio.\nPress Super+Shift+N to stop.",
    )

    stop_event = threading.Event()
    stop_reason_lock = threading.Lock()
    stop_reason: list[str | None] = [None]

    def request_stop(reason: str) -> None:
        with stop_reason_lock:
            if stop_reason[0] is None:
                stop_reason[0] = reason
                log(f"Stop requested ({reason}); sending SIGINT to ffmpeg (PID {proc.pid})")
                try:
                    proc.send_signal(signal.SIGINT)
                except ProcessLookupError:
                    pass
        stop_event.set()

    def handle_signal(signum, _frame) -> None:
        request_stop("manual")

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    def reminder_loop() -> None:
        while not stop_event.wait(REMINDER_INTERVAL_SEC):
            if proc.poll() is not None:
                break
            elapsed_str = fmt_duration(time.time() - started_at)
            log(f"Reminder notification fired ({elapsed_str} elapsed)")
            notify(
                "Meeting Recording Still Running",
                f"Active for {elapsed_str}.\nPress Super+Shift+N to stop.",
            )

    reminder_thread = threading.Thread(target=reminder_loop, daemon=True)
    reminder_thread.start()

    # Stream ffmpeg stderr in small chunks so silencedetect triggers in real time
    buf = b""
    assert proc.stderr is not None
    while True:
        chunk = proc.stderr.read(256)
        if not chunk:
            break
        buf += chunk
        while b"\n" in buf or b"\r" in buf:
            idx_n = buf.find(b"\n")
            idx_r = buf.find(b"\r")
            candidates = [i for i in (idx_n, idx_r) if i != -1]
            cut = min(candidates)
            raw_line = buf[:cut].decode("utf-8", errors="replace").strip()
            buf = buf[cut + 1 :]
            if not raw_line:
                continue
            if not raw_line.startswith("size="):
                log(f"ffmpeg: {raw_line}")
            if "silence_start:" in raw_line:
                request_stop("silence")

    proc.wait()
    stop_event.set()
    clear_state_if_owner(os.getpid())

    elapsed = time.time() - started_at
    reason = stop_reason[0]
    if reason is None:
        reason = "max_duration" if elapsed >= MAX_DURATION_SEC - 10 else "manual"

    if reason == "silence" and elapsed > SILENCE_TIMEOUT_SEC + 5:
        keep_sec = max(5.0, elapsed - SILENCE_TIMEOUT_SEC + 5.0)
        log(f"Trimming trailing silence: keeping first {keep_sec:.1f}s of {elapsed:.1f}s")
        trim_wav(mic_wav, keep_sec, log)
        trim_wav(sys_wav, keep_sec, log)
        effective_duration = keep_sec
    else:
        effective_duration = elapsed

    meta["duration_sec"] = effective_duration
    meta["stop_reason"] = reason
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    dur_str = fmt_duration(effective_duration)
    if reason == "silence":
        notify(
            "Meeting Auto-Stopped (Silence)",
            f"No audio detected for {SILENCE_TIMEOUT_SEC // 60}m ({dur_str} kept).\n"
            "Transcribing and summarizing in background...",
        )
    elif reason == "max_duration":
        notify(
            "Meeting Auto-Stopped (3h Limit)",
            f"Reached 3-hour cap ({dur_str}).\nTranscribing and summarizing in background...",
        )
    else:
        notify(
            "Meeting Recording Stopped",
            f"Recorded {dur_str}.\nTranscribing and summarizing in background...",
        )

    return process_session(session_dir)


def start_recording(topic: str | None = None) -> int:
    existing = read_state()
    if existing:
        elapsed = fmt_duration(time.time() - float(existing.get("started_at", time.time())))
        print(f"Already recording ({elapsed} elapsed, PID {existing['worker_pid']}).")
        return 0

    try:
        mic_source, mic_desc, monitor_source, sink_desc = get_audio_devices()
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        notify("Meeting Recording Failed", str(exc), urgency="critical")
        return 1

    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    session_dir = SESSIONS_DIR / stamp
    session_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "topic": topic,
        "mic_source": mic_source,
        "mic_desc": mic_desc,
        "monitor_source": monitor_source,
        "sink_desc": sink_desc,
        "started_at": time.time(),
    }
    (session_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    worker_log = (session_dir / "worker.log").open("ab")
    subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "_record", str(session_dir)],
        stdin=subprocess.DEVNULL,
        stdout=worker_log,
        stderr=worker_log,
        start_new_session=True,
        close_fds=True,
    )
    worker_log.close()

    # Wait briefly for state file to confirm worker launched cleanly
    for _ in range(30):
        if read_state():
            print(f"Recording started (session: {session_dir})")
            return 0
        time.sleep(0.1)

    print(f"Recording worker launched; check {session_dir / 'worker.log'} if it did not start.")
    return 0


def stop_recording() -> int:
    state = read_state()
    if not state:
        print("No active meeting recording.")
        notify("Meeting Note", "No active recording to stop.")
        return 0
    pid = int(state["worker_pid"])
    try:
        os.kill(pid, signal.SIGTERM)
        print(f"Stopping meeting recording (PID {pid})...")
    except ProcessLookupError:
        STATE_FILE.unlink(missing_ok=True)
        print("Recording process already exited.")
    return 0


def show_status() -> int:
    state = read_state()
    if not state:
        print("Idle (not recording)")
        return 0
    elapsed = fmt_duration(time.time() - float(state.get("started_at", time.time())))
    topic = state.get("topic") or "Auto-titled"
    print(f"Recording: {topic} ({elapsed} elapsed, PID {state['worker_pid']})")
    return 0


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "toggle"

    if cmd == "_record":
        if len(args) < 2:
            print("Usage: meeting-note _record <session_dir>", file=sys.stderr)
            return 2
        return record_worker(Path(args[1]))

    if cmd == "process":
        if len(args) < 2:
            print("Usage: meeting-note process <session_dir> [topic]", file=sys.stderr)
            return 2
        topic = " ".join(args[2:]).strip() or None
        return process_session(Path(args[1]), topic_override=topic)

    if cmd == "status":
        return show_status()

    if cmd in ("-h", "--help", "help"):
        print(
            "Usage: meeting-note <command> [args]\n"
            "  toggle [topic]             Start recording if idle, or stop & process if active\n"
            "  start [topic]              Start recording in the background\n"
            "  stop                       Stop active recording and process note in background\n"
            "  status                     Show whether a recording is currently active\n"
            "  process <dir> [topic]      Re-run transcription/summarization on a saved session\n"
        )
        return 0

    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("w", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        if cmd == "toggle":
            topic = " ".join(args[1:]).strip() or None
            return stop_recording() if read_state() else start_recording(topic)
        if cmd == "start":
            topic = " ".join(args[1:]).strip() or None
            return start_recording(topic)
        if cmd == "stop":
            return stop_recording()

    print(f"Unknown command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
