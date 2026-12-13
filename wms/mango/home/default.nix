{ inputs, ... }:
{
  imports = [
    inputs.mangowm.hmModules.mango
    ../../../core/home
    ../../../common/wayland/noctalia
    ../../../common/wayland/screenshot
    ../../../common/wayland/rofi
    ../../../common/wayland/hyprlock
    ../../../common/scripts/browser.nix
    ./hypridle
    ./mango.nix
    ./packages.nix
    ./cursor.nix
    ./calendar.nix
  ];

  # Enable the MangoWM home-manager module
  wayland.windowManager.mango.enable = true;
}
