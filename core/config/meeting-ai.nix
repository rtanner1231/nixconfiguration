{
  config,
  lib,
  pkgs,
  profile,
  ...
}:
let
  cfg = config.meetingAi;

  # Quantized English Whisper small model (~190 MB) stored declaratively in /nix/store
  # so rclonebackup never syncs model binaries to Google Drive.
  whisperModel = pkgs.fetchurl {
    url = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.en-q5_1.bin";
    hash = "sha256-v9/0iU3Ldrv2R9ViY+oqlmRUI/FmkXb0hEob+OR4rTA=";
  };

  meetingNote = pkgs.writeShellApplication {
    name = "meeting-note";
    runtimeInputs = with pkgs; [
      python3
      ffmpeg
      whisper-cpp
      wireplumber
      libnotify
      coreutils
      util-linux
    ];
    text = ''
      export MEETING_NOTE_VAULT="''${MEETING_NOTE_VAULT:-${cfg.vaultPath}}"
      export MEETING_NOTE_SUBDIR="''${MEETING_NOTE_SUBDIR:-${cfg.meetingsSubdir}}"
      export MEETING_NOTE_MODEL="''${MEETING_NOTE_MODEL:-${cfg.ollamaModel}}"
      export MEETING_NOTE_WHISPER_MODEL="''${MEETING_NOTE_WHISPER_MODEL:-${whisperModel}}"
      export MEETING_NOTE_MAX_DURATION="''${MEETING_NOTE_MAX_DURATION:-${toString cfg.maxDurationSeconds}}"
      export MEETING_NOTE_REMINDER_INTERVAL="''${MEETING_NOTE_REMINDER_INTERVAL:-${toString cfg.reminderIntervalSeconds}}"
      export MEETING_NOTE_SILENCE_TIMEOUT="''${MEETING_NOTE_SILENCE_TIMEOUT:-${toString cfg.silenceTimeoutSeconds}}"
      export MEETING_NOTE_FFMPEG="${pkgs.ffmpeg}/bin/ffmpeg"
      export MEETING_NOTE_WHISPER="${pkgs.whisper-cpp}/bin/whisper-cli"
      export MEETING_NOTE_WPCTL="${pkgs.wireplumber}/bin/wpctl"
      export MEETING_NOTE_NOTIFY="${pkgs.libnotify}/bin/notify-send"
      export MEETING_NOTE_NICE="${pkgs.coreutils}/bin/nice"
      export MEETING_NOTE_IONICE="${pkgs.util-linux}/bin/ionice"
      exec ${pkgs.python3}/bin/python3 ${./scripts/meeting-note.py} "$@"
    '';
  };
in
{
  options.meetingAi = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Enable local CPU-only AI meeting capture, transcription, and Obsidian summarization.";
    };

    vaultPath = lib.mkOption {
      type = lib.types.str;
      default = "/home/${profile.user}/Documents/Obsidian/Myron";
      description = "Absolute path to the Obsidian vault.";
    };

    meetingsSubdir = lib.mkOption {
      type = lib.types.str;
      default = "Meetings";
      description = "Subdirectory inside the Obsidian vault for generated meeting notes.";
    };

    ollamaModel = lib.mkOption {
      type = lib.types.str;
      default = "qwen2.5:3b";
      description = "Ollama model tag used for CPU meeting summarization.";
    };

    maxDurationSeconds = lib.mkOption {
      type = lib.types.int;
      default = 10800;
      description = "Hard cap on recording length in seconds (default: 3 hours).";
    };

    reminderIntervalSeconds = lib.mkOption {
      type = lib.types.int;
      default = 1800;
      description = "Desktop notification reminder interval while recording (default: 30 minutes).";
    };

    silenceTimeoutSeconds = lib.mkOption {
      type = lib.types.int;
      default = 600;
      description = "Auto-stop recording after this many seconds of silence on both channels (default: 10 minutes).";
    };
  };

  config = lib.mkIf cfg.enable {
    services.ollama = {
      enable = true;
      package = pkgs.ollama-cpu;
      loadModels = [ cfg.ollamaModel ];
      environmentVariables = {
        OLLAMA_KEEP_ALIVE = "0"; # Unload model immediately after summarization
        OLLAMA_FLASH_ATTENTION = "1"; # Reduce memory spikes on long transcripts
        OLLAMA_KV_CACHE_TYPE = "q8_0"; # Halve KV cache RAM footprint
        OLLAMA_NUM_PARALLEL = "1"; # Single summary job at a time
      };
    };

    # Deprioritize the Ollama daemon itself so background summaries never impact calls or desktop responsiveness.
    systemd.services.ollama.serviceConfig = {
      Nice = 19;
      IOSchedulingClass = "idle";
    };

    environment.systemPackages = [
      meetingNote
      pkgs.whisper-cpp
      pkgs.libnotify
      pkgs.ffmpeg
    ];
  };
}
