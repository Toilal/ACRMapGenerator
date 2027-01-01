### Fixed

- **A location with a logo of its own and no tile of its own** (#767): the build stopped at "Could not find file ...
  T_RallyWales.uasset", and nothing was installed. `mods/additive/build.ps1` did not ask for the game's logo texture, which
  the own logo is written into (fork extension).
