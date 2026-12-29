### Changed

- **The builder work folder has a default** (#338): `builder` in the app's data folder
  (`%LOCALAPPDATA%\ACRMapGenerator` on Windows, `~/.local/share/ACRMapGenerator` on Linux), when that is on the game's
  drive. With the game on another drive, it is still yours to choose. A folder chosen before stays. Change… opens in the
  current folder, no longer in the one above it.

### Fixed

- **Linux: a builder work folder on another file system than the game's is refused**, as on another drive on Windows: the
  builder cannot hard-link the game's files from there.
