{ pkgs, ... }:

{
  services.hypridle = {
    enable = true;
    settings = {
      general = {
        after_sleep_cmd = "${pkgs.wlopm}/bin/wlopm --on '*'";
      };

      listener = {
        timeout = 300;
        on-timeout = "${pkgs.wlopm}/bin/wlopm --off '*'";
        on-resume = "${pkgs.wlopm}/bin/wlopm --on '*'";
      };
    };
  };
}
