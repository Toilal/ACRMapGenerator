### Added

- **Any file of the game, here or from the PC that has it** (#745): `acr-map-generator game-files find` looks for the files
  of the installed game by name, and `get` reads them: a texture, a mesh or a material as the 3D view has it, all that is
  read in a package as `.json`, or the file itself. With the game on another PC they come from there. How:
  docs/remote-mode.md, The files of the game.

### Changed

- **The 3D view can show any model, material or texture of the game** (#745): the PC with the game no longer has a fixed
  list of them, so that a new one does not need it changed and restarted.
