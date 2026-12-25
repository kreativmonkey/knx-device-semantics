{
  description = "KNX Device Semantics development environment";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs =
    { nixpkgs, ... }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      devShells = forAllSystems (pkgs: {
        default = pkgs.mkShell {
          packages = with pkgs; [
            python312
            uv
            just
            nodejs
            actionlint
          ];
          UV_PYTHON = "${pkgs.python312}/bin/python3.12";
          shellHook = ''echo "Development shell ready. Run just to list commands." >&2'';
        };
      });

      formatter = forAllSystems (pkgs: pkgs.nixfmt);
    };
}
