### Fixed

- **The command line's `new` gave every stage France's projection** (#689): outside mainland France, the route imported next
  measured wrong and the country's own terrain was not used. The projection is now the country's at the start of the line.
  `import-route` with `--crs` now changes it in a stage that exists too: import such a stage's route again with it. The
  next Build then makes the route again, and fetches again the terrain and the other data that were in the old projection.
