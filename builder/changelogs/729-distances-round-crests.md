### Fixed

- **A build stopped at "distance calls became a row" on a stage with many crests** (#729): a call without a corner splits
  the distance round it in two, and the check counted those as dropped, though their rows were in the table. They are
  now counted. The pacenotes themselves do not change. `stage-selftest --pacenote-map <config/pacenote-map.toml>` covers it.
