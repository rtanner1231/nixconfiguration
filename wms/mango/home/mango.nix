{
  pkgs,
  profile,
  ...
}:
let
  isL2 = profile.name == "l2";
  yaziCmd =
    if isL2 then
      "${pkgs.ghostty}/bin/ghostty --class=com.rick.yazi --window-padding-x=12 --window-padding-y=12 -e ${pkgs.yazi}/bin/yazi"
    else
      "${pkgs.kitty}/bin/kitty --class com.rick.yazi -o remember_window_size=no -o window_padding_width=12 ${pkgs.yazi}/bin/yazi";
in
{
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
