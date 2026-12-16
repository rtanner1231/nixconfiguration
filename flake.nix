{
  description = "System Flake";
  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable";
    home-manager = {
      url = "github:nix-community/home-manager";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    nix-sweep = {
      url = "github:jzbor/nix-sweep";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    zen-browser.url = "github:0xc000022070/zen-browser-flake";
    suitecloud.url = "github:rtanner1231/suitecloud-nix";
    niri-flake = {
      url = "github:sodiboo/niri-flake";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    noctalia = {
      url = "github:noctalia-dev/noctalia";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    wayscriber = {
      url = "github:devmobasa/wayscriber";
    };
    noctalia-calendar = {
      url = "path:/home/rick/projects/noctalia-calendar";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    mddog = {
      url = "github:qu8n/mddog";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    # next-event = {
    #   url = "path:/home/rick/projects/qshell-next-event";
    #   inputs.nixpkgs.follows = "nixpkgs";
    # };
    mangowm = {
      url = "github:mangowm/mango";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    dms = {
      url = "github:AvengeMedia/DankMaterialShell/stable";
      # inputs.nixpkgs.follows = "nixpkgs";
    };
    dms-plugin-registry = {
      url = "github:AvengeMedia/dms-plugin-registry";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    # quickshell = {
    #   url = "git+https://git.outfoxxed.me/quickshell/quickshell";
    #   inputs.nixpkgs.follows = "nixpkgs";
    # };
    helium = {
      url = "github:schembriaiden/helium-browser-nix-flake";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    opencode = {
      url = "github:anomalyco/opencode";
    };
    hex = {
      url = "github:anomalyco/hex";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.home-manager.follows = "home-manager";
    };
  };
  outputs =
    {
      self,
      nixpkgs,
      niri-flake,
      mangowm,
      ...
    }@inputs:
    let
      wms = [
        { name = "gnome"; }
        { name = "cinnamon"; }
        { name = "kde"; }
        { name = "hyprland"; }
        {
          name = "niri";
          additionalModules = [ niri-flake.nixosModules.niri ];
        }
        { name = "cosmic"; }
        {
          name = "mango";
          additionalModules = [
            mangowm.nixosModules.mango
          ];
        }
      ];
      profiles = [
        {
          name = "l2";
          path = ./profiles/l2;
          user = "rick";
          git = {
            userName = "Richard Tanner";
            userEmail = "rtanner@myron.com";
          };
        }
        {
          name = "l1";
          path = ./profiles/l1;
          user = "rick";
          git = {
            userName = "Richard Tanner";
            userEmail = "rtanner@myron.com";
          };
        }
      ];
      system = "x86_64-linux";
      makeSystem =
        {
          profile,
          additionalModules ? [ ],
          wm,
        }:
        nixpkgs.lib.nixosSystem {
          inherit system;
          specialArgs = {
            inherit wm inputs profile;
          };
          # Removed niri-flake from the base modules list
          modules = [
            profile.path
            inputs.nix-sweep.nixosModules.default
            inputs.hex.nixosModules.default
          ]
          ++ additionalModules;
        };
      allCombinations = nixpkgs.lib.concatMap (
        profile:
        builtins.map (wmObj: {
          name = "${profile.name}-${wmObj.name}";
          value = makeSystem {
            profile = profile;
            wm = wmObj.name;
            additionalModules = wmObj.additionalModules or [ ];
          };
        }) wms

      ) profiles;
    in
    {
      nixosConfigurations = nixpkgs.lib.listToAttrs allCombinations;
    };
}
