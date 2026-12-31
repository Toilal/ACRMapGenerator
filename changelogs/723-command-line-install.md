### Added

- **From a route file to the game on the command line** (#723): `install` puts built stages in the game, as 8 · Install does, and
  `uninstall` takes them out; both take stage ids, or `--all` and a project. `new` with `--name` and
  `--country` makes a new project. `list`, `install` and `uninstall` have `--json`, for scripts and AI tools.

### Fixed

- **`import-route` into a stage made by `new`** left its name as "TODO", and the stage could not be built until it was filled in by
  hand (#723). The name now comes from the route file, as for a new stage.
- **`import-route <stage> <file>`** took the stage's code from the first word of the line's name, not from the stage (#723): the app did
  not find the stage, and a project with two such lines did not open. The code is now the stage's, and the line's whole name is its name.
