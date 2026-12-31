### Added

- **Japan's own terrain** (#726): Fetch gets it from the elevation tiles of GSI, the national mapping agency, instead of the
  worldwide 30 m model: 1 m from airborne laser in most of the country, else 5 m or 10 m. The Log says how much of a stage came
  from each. A stage made before gets it at its next Fetch. Trees and buildings are not included yet
  ([more](docs/data-sources.md#japan)).
