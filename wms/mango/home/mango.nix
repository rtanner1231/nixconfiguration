{
  pkgs,
  inputs,
  profile,
  ...
}:
let
  isL2 = profile.name == "l2";
  mmsg = "${inputs.mangowm.packages.${pkgs.stdenv.hostPlatform.system}.default}/bin/mmsg";
  jq = "${pkgs.jq}/bin/jq";

  # Per-monitor single scratchpad toggle:
  # Minimizes any other visible scratchpad on the currently active monitor
  # (leaving scratchpads on other monitors untouched), then toggles the target.
  mangoScratchpad = pkgs.writeShellScriptBin "mango-scratchpad" ''
    set -euo pipefail
    regex="$1"
    cmd="$2"

    active_mon=$(${mmsg} get all-monitors | ${jq} -r '.monitors[] | select(.active) | .name' | head -n1)

    if [ -n "$active_mon" ]; then
      other_ids=$(${mmsg} get all-clients | ${jq} -r --arg mon "$active_mon" --arg re "$regex" '
        .clients[]
        | select(.is_namedscratchpad == true and .is_visible == true and .is_minimized == false and .monitor == $mon)
        | select(((.appid // "") | test($re)) | not)
        | .id
      ')
      for id in $other_ids; do
        ${mmsg} dispatch minimized "client,''${id}" >/dev/null || true
      done
    fi

    exec ${mmsg} dispatch "toggle_named_scratchpad,''${regex},none,''${cmd}"
  '';

  yaziCmd =
    if isL2 then
      "${pkgs.ghostty}/bin/ghostty --class=com.rick.yazi --window-padding-x=12 --window-padding-y=12 -e ${pkgs.yazi}/bin/yazi"
    else
      "${pkgs.kitty}/bin/kitty --class com.rick.yazi -o remember_window_size=no -o window_padding_width=12 ${pkgs.yazi}/bin/yazi";
in
{
  home.packages = [ mangoScratchpad ];

  wayland.windowManager.mango = {
    enable = true;

    systemd.variables = [
      "DISPLAY"
      "WAYLAND_DISPLAY"
      "XDG_CURRENT_DESKTOP"
      "XDG_SESSION_TYPE"
      "NIXOS_OZONE_WL"
      "XCURSOR_THEME"
      "XCURSOR_SIZE"
      "MANGO_INSTANCE_SIGNATURE"
    ];

    # Mango expects autostart scripts as a raw shell string (no shebang)
    autostart_sh = ''
      noctalia &
      wayscriber --daemon &
    '';

    # Mango expects the configuration as a raw string matching config.conf
    extraConfig = ''
      var=yazi_cmd,${yaziCmd}
      ${builtins.readFile ./settings/general.conf}
      ${builtins.readFile ./settings/appearance.conf}
      ${builtins.readFile ./settings/layouts.conf}
      ${builtins.readFile ./settings/bindings.conf}
      ${builtins.readFile ./settings/rules.conf}
    '';
  };

  # Keep GTK dark mode preference alongside Mango
  dconf.settings = {
    "org/gnome/desktop/interface" = {
      "color-scheme" = "prefer-dark";
    };
  };
}
