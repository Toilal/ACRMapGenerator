### Added

- **From a route file to the game on the command line** (#723): `install` puts built stages in the game, as 8 · Install does, and
  `uninstall` takes them out; both take stage ids, or a project's name for all its stages. `new` makes the project too, with
  `--name` and `--country`. `list`, `install` and `uninstall` have `--json`, for scripts and AI tools.

### Fixed

- **`import-route` into a stage made by `new`** left its name as "TODO", and the stage could not be built until it was filled in by
  hand (#723). The name now comes from the route file, as for a new stage.
