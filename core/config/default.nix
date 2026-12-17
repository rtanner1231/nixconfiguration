# Edit this configuration file to define what should be installed on
# your system.  Help is available in the configuration.nix(5) man page
# and in the NixOS manual (accessible by running ‘nixos-help’).

{
  pkgs,
  ...
}:

{
  imports = [
    # Include the results of the hardware scan.
    # ./temp-overlays.nix
    ./boot.nix
    ./services.nix
    ./packages.nix
    ./settings.nix
    ./env.nix
    ./sudo.nix
    ./rclone.nix # must be set up using rclone config
    ./distrobox.nix
    # ./vm.nix
    ./tailscale.nix
    ./printNode.nix
    ./meeting-ai.nix
    # ./temp.nix
  ];

}
