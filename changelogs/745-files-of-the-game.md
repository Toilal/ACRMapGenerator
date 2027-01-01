### Added

- **Find and read any file of your installed game** (#745): `acr-map-generator game-files find` looks for them by name, and
  `extract` reads them: a texture, a mesh or a material as the 3D view has it, all that is read in a package as `.json`, or the
  file itself. What is read stays on your PC. How: docs/game-files.md.

### Changed

- **The 3D view can show any model, material or texture of the game** (#745): those it reads are no longer a fixed list, so
  that one added to the app needs no second list kept up to date.
