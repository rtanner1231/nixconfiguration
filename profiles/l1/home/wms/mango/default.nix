{ lib, ... }:
{
  wayland.windowManager.mango.extraConfig = lib.mkAfter ''
    # Profile l1 Monitor Rules
    monitor_rule=name:^eDP-1$,width:3840,height:2160,refresh:60,x:0,y:0,scale:2
    monitor_rule=name:^HDMI-A-1$,width:1920,height:1080,refresh:60,x:1920,y:0,scale:1
  '';
}
