{ lib, ... }:
{
  wayland.windowManager.mango.extraConfig = lib.mkAfter ''
    # Profile l2 Monitor Rules & Performance Overrides
    monitor_rule=name:^eDP-1$,width:1920,height:1080,refresh:60.049,x:0,y:0,scale:1
    blur=0
    shadows=0
  '';
}
