# MangoWM Keybindings Cheat Sheet

Source of truth: [`home/settings/bindings.conf`](./home/settings/bindings.conf)

## Core & Applications

| Shortcut | Action |
| :--- | :--- |
| `SUPER + U` / `SUPER + Return` | Open terminal (`ghostty`) |
| `SUPER + SHIFT + Return` | Open terminal (`kitty`) |
| `SUPER + Y` | Open floating file manager (`yazi`) |
| `SUPER + Q` | Close focused window |
| `SUPER + SHIFT + R` | Reload Mango config |
| `SUPER + SHIFT + M` | Quit Mango session |

## Noctalia Shell, Screenshots & Dictation

| Shortcut | Action |
| :--- | :--- |
| `SUPER + D` | Toggle Noctalia app launcher |
| `SUPER + B` | Toggle Noctalia clipboard history |
| `SUPER + CTRL + Z` | Toggle Noctalia session / power menu |
| `ALT + Tab` | Noctalia window switcher (forward, hold-to-select) |
| `ALT + SHIFT + Tab` | Noctalia window switcher (reverse, hold-to-select) |
| `Print` | Region screenshot (Noctalia) |
| `SUPER + Print` | Region screenshot + annotate (`satty`) |
| `SUPER + Space` | Toggle Hex voice dictation |
| `CTRL + ALT + V` | Paste last Hex dictation |
| `SUPER + SHIFT + N` | Toggle local AI meeting note recording |

## Named Scratchpads (Special Workspaces)

Launches the app on first press; shows/hides it on subsequent presses (cross-monitor, one active per monitor).

| Shortcut | App |
| :--- | :--- |
| `SUPER + CTRL + O` | Obsidian |
| `SUPER + CTRL + A` | OpenCode Desktop |
| `SUPER + CTRL + T` | Thunderbird |
| `SUPER + CTRL + F` | Firefox |
| `SUPER + CTRL + B` | Bruno |
| `SUPER + CTRL + C` | Google Chat |

## Window Focus, State & Overviews

| Shortcut | Action |
| :--- | :--- |
| `SUPER + H / J / K / L` | Focus window left / down / up / right (also cycles monocle stack) |
| `SUPER + Tab` | Focus next window in stack |
| `SUPER + F` | Toggle maximize (keeps bar) |
| `SUPER + SHIFT + F` | Toggle fullscreen |
| `SUPER + ALT + F` | Toggle floating |
| `SUPER + Z` | Swap focused window with master (tile layout) |
| `SUPER + SHIFT + Space` | Restore last minimized window |
| `SUPER + O` | Toggle window overview |
| `SUPER + SHIFT + O` | Toggle workspace overview (occupied tags) |

## Moving Windows & Monitors

| Shortcut | Action |
| :--- | :--- |
| `SUPER + ALT + H / L` | Focus monitor left / right |
| `ALT + SHIFT + Left / Right` | Focus monitor left / right |
| `SUPER + SHIFT + H / L` | Move focused window to left / right monitor |
| `SUPER + SHIFT + K / J` | Swap window left / right |
| `SUPER + SHIFT + Arrows` | Swap window left / right / up / down |
| `CTRL + SUPER + Left / Right` | Move focused window to previous / next tag |

## Tags (Workspaces 1–10)

| Shortcut | Action |
| :--- | :--- |
| `SUPER + 1..9`, `SUPER + 0` | Switch to tag 1–9 / tag 10 |
| `SUPER + SHIFT + 1..9`, `SUPER + SHIFT + 0` | Send focused window to tag 1–10 silently (no follow) |
| `SUPER + CTRL + 1..9`, `SUPER + CTRL + 0` | Toggle viewing tag 1–10 alongside current tag |
| `SUPER + SHIFT + CTRL + 1..9`, `0` | Pin / unpin focused window to tag 1–10 |
| `SUPER + CTRL + H / L` | Switch to previous / next tag |
| `CTRL + Left / Right` | Switch to previous / next occupied tag |

## Layouts, Scroller & Gaps

Layout cycle order (`circle_layout`): `scroller` → `dwindle` → `tile` → `monocle`.

| Shortcut | Action |
| :--- | :--- |
| `SUPER + SHIFT + Tab` / `SUPER + N` | Cycle layout (`scroller`, `dwindle`, `tile`, `monocle`) |
| `SUPER + W` | Set scroller column width to `1.0` (100%) |
| `SUPER + SHIFT + W` | Set scroller column width to `0.5` (50%) |
| `ALT + X` | Cycle scroller width presets (`0.5`, `0.8`, `1.0`) |
| `SUPER + S` / `SUPER + SHIFT + S` | Set layout: `scroller` / `vertical_scroller` |
| `SUPER + T` / `SUPER + SHIFT + T` | Set layout: `tile` / `right_tile` |
| `SUPER + M` | Set layout: `monocle` |
| `SUPER + V` / `SUPER + SHIFT + V` | Set layout: `vertical_tile` / `vertical_grid` |
| `SUPER + SHIFT + U` | Set layout: `deck` |
| `SUPER + C` | Set layout: `center_tile` |
| `SUPER + G` | Set layout: `grid` |
| `SUPER + SHIFT + X` / `Z` | Increase / decrease gaps |
| `SUPER + SHIFT + G` | Toggle gaps on/off |

## Mouse & Scroll Wheel

| Input | Action |
| :--- | :--- |
| `SUPER + Left Drag` | Move window |
| `SUPER + Right Drag` | Resize window |
| `Middle Click` *(in overview)* | Toggle maximize |
| `SUPER + Scroll Up / Down` | Switch to previous / next tag |
| `SUPER + CTRL + Scroll Up / Down` | Focus window left / right |

## Hardware / Media Keys

| Key | Action |
| :--- | :--- |
| `XF86AudioRaiseVolume` / `LowerVolume` | Volume up / down (Noctalia OSD) |
| `XF86AudioMute` / `XF86AudioMicMute` | Toggle output / mic mute (Noctalia OSD) |
| `XF86AudioPlay` / `Pause` | Play / pause active media player |
| `XF86AudioNext` / `Prev` | Next / previous track |
| `XF86MonBrightnessUp` / `Down` | Brightness up / down (Noctalia OSD) |
