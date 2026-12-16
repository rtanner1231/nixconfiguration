{
  config,
  pkgs,
  inputs,
  lib,
  ...
}:
let
  noctaliaPkg = inputs.noctalia.packages.${pkgs.stdenv.hostPlatform.system}.default;

  # Formats xdg-desktop-portal-wlr's raw "Monitor: ..." / "Window: ... (<hex>)"
  # candidates into clean "Title\tSubtitle" entries for Noctalia's dmenu picker,
  # then outputs the exact original line expected by xdg-desktop-portal-wlr.
  mangoScreencastChooser = pkgs.writeShellScript "mango-screencast-chooser" ''
    set -euo pipefail

    raw_lines=()
    display_lines=()

    while IFS= read -r line; do
      [ -z "$line" ] && continue
      raw_lines+=("$line")

      clean_line="''${line//$'\t'/ }"
      if [[ "$clean_line" =~ ^Monitor:\ ([^[:space:]]+)\ (.*)$ ]]; then
        mon_name="''${BASH_REMATCH[1]}"
        mon_desc="''${BASH_REMATCH[2]}"
        mon_desc="''${mon_desc%" ($mon_name)"}"
        display="''${mon_name}"$'\t'"Monitor · ''${mon_desc}"
      elif [[ "$clean_line" =~ ^Window:\ (.*)\ \(([0-9a-fA-F]+)\)$ ]]; then
        win_title="''${BASH_REMATCH[1]}"
        win_id="''${BASH_REMATCH[2]}"
        display="''${win_title}"$'\t'"Window"
        for existing in "''${display_lines[@]}"; do
          if [ "$existing" = "$display" ]; then
            display="''${win_title}"$'\t'"Window · ''${win_id:0:6}"
            break
          fi
        done
      else
        display="$clean_line"
      fi

      display_lines+=("$display")
    done

    if [ "''${#raw_lines[@]}" -eq 0 ]; then
      exit 0
    fi

    menu_input=$(printf '%s\n' "''${display_lines[@]}")

    if ${noctaliaPkg}/bin/noctalia msg status >/dev/null 2>&1; then
      selected=$(printf '%s\n' "$menu_input" | ${noctaliaPkg}/bin/noctalia dmenu -p "Share screen or window") || exit 0
    else
      selected=$(printf '%s\n' "$menu_input" | ${pkgs.rofi}/bin/rofi -dmenu -p "Share screen or window") || exit 0
    fi

    for i in "''${!display_lines[@]}"; do
      if [ "''${display_lines[$i]}" = "$selected" ]; then
        printf '%s\n' "''${raw_lines[$i]}"
        exit 0
      fi
    done
  '';
in
{
  services.greetd = {
    enable = true;
    settings = {
      default_session = {
        command = "${pkgs.tuigreet}/bin/tuigreet --time --remember --remember-session --sessions ${config.services.displayManager.sessionData.desktops}/share/wayland-sessions";
        user = "greeter";
      };
    };
  };

  hardware.graphics = {
    enable = true;
    extraPackages = with pkgs; [
      nvidia-vaapi-driver
    ];
  };

  services.gvfs.enable = true;
  services.xserver.enable = false;

  services.gnome.evolution-data-server.enable = true;
  services.gnome.gnome-online-accounts.enable = true;

  programs.dconf.enable = true;

  services.upower.enable = true;
  services.power-profiles-daemon.enable = true;
  hardware.bluetooth.enable = true;
  security.pam.services.greetd.enableGnomeKeyring = true;

  programs.mango.enable = true;
  programs.mango.addLoginEntry = false;

  # Use Noctalia's built-in dmenu picker (with clean labels and rofi fallback)
  # so xdg-desktop-portal-wlr shows both monitors and individual windows.
  xdg.portal.wlr.settings = {
    screencast = {
      chooser_type = "dmenu";
      chooser_cmd = "${mangoScreencastChooser}";
    };
  };

  # Custom wrapper for MangoWM so that it sources the system and user profiles
  # before starting. Mango itself exports WAYLAND_DISPLAY, XDG_CURRENT_DESKTOP,
  # and MANGO_INSTANCE_SIGNATURE to D-Bus/systemd after starting.
  services.displayManager.sessionPackages = [
    (pkgs.runCommand "mango-wayland-session"
      {
        passthru.providedSessions = [ "mango" ];
      }
      ''
        mkdir -p $out/share/wayland-sessions
        cat > $out/share/wayland-sessions/mango.desktop <<EOF
        [Desktop Entry]
        Name=Mango
        DesktopNames=mango;wlroots
        Comment=Mango Wayland Compositor
        Exec=${pkgs.writeShellScript "mango-wrapper" ''
          if [ -f /etc/profile ]; then
            . /etc/profile
          fi
          if [ -f "$HOME/.profile" ]; then
            . "$HOME/.profile"
          fi

          exec ${inputs.mangowm.packages.${pkgs.stdenv.hostPlatform.system}.default}/bin/mango
        ''}
        Type=Application
        EOF
      ''
    )
  ];

  environment.systemPackages = with pkgs; [
    inputs.noctalia.packages.${pkgs.stdenv.hostPlatform.system}.default
    adwaita-icon-theme
    xwayland-satellite
    upower
    bluez
    python3
    evolution-data-server
    evolution
    gnome-control-center
  ];

  environment.sessionVariables = {
    _JAVA_AWT_WM_NONREPARENTING = "1";
    QT_QPA_PLATFORM = "wayland";
    NIXOS_OZONE_WL = "1";
    MOZ_ENABLE_WAYLAND = "1";
    ELECTRON_OZONE_PLATFORM_HINT = "auto";
    XDG_MENU_PREFIX = "plasma-";
    QSG_RENDER_LOOP = "basic";

    GI_TYPELIB_PATH = lib.makeSearchPath "lib/girepository-1.0" (
      with pkgs;
      [
        evolution-data-server
        libical
        glib.out
        libsoup_3
        json-glib
        gobject-introspection
      ]
    );
  };
}
