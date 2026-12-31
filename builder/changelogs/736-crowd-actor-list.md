### Fixed

- **A build stopped at "the level's actor list is not in its data" on a stage with many spectators** (#736): with 40, 45, 50 ...
  groups of living spectators, the copies of their voices were written at the wrong place in the crowd's level. The list is
  now looked for behind the level's properties. `stage-selftest --crowd-cell` covers up to 100 groups.
