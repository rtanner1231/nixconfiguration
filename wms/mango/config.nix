{
  config,
  pkgs,
  inputs,
  lib,
  ...
}:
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
