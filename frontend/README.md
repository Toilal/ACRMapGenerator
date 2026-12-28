# The app's page

The page the app's window shows ([pywebview](https://pywebview.flowrl.com)). [Vite](https://vite.dev) builds it into
`src/acr_map_generator/gui/web/`, which is not versioned.

It needs Node 26, the version in `.node-version`. With [fnm](https://github.com/Schniz/fnm), in this folder:

```
fnm install
fnm use
```

## Commands

In this folder:

| Command | What it does |
|---|---|
| `npm ci` | installs the packages: first, and after a pull that changes `package-lock.json` |
| `npm run build` | checks the types, then builds the page the app opens |
| `npm run dev` | serves the page from the sources, for development (below) |
| `npm run lint` | Biome: in Vue and TypeScript, its recommended and Vue rules, and in `.ts` files the promises nobody waits for; in the `.js` files, the names neither declared nor imported |
| `npm test` | runs the unit tests ([Vitest](https://vitest.dev)); `npx vitest` runs them again at each change |

## Seeing changes as you make them

Once the packages are installed (`npm ci`), nothing needs building. In one command, at the root of the repository:

```
uv run --extra gui acr-map-generator-gui --dev
```

It starts Vite and the app, each line they print after `[frontend]` or `[backend]`, and stops both when the window is
closed or with Ctrl+C.

Or in two terminals, to start the app again without Vite. In this folder:

```
npm run dev
```

then at the root the same command, which uses the Vite already running:

```
uv run --extra gui acr-map-generator-gui --dev
```

A file saved shows without starting the app again:

- **A Vue component, the styles**: at once.
- **Another script, `index.html`**: the page reloads.
- **Python** (`src/acr_map_generator/`): the functions are replaced in the running app
  ([jurigged](https://github.com/breuleux/jurigged)), which prints what it reloaded. The window, the project open and its
  edits stay.

What Python's covers:

| Change | In the running app |
|---|---|
| a function's or a method's body, its arguments, a new function, class or file | yes, also for the objects made before |
| a constant, also where another module imports it; a `functools.cache` | yes; not another constant computed from it |
| a step of `pipeline.STEPS`, a data provider's method | yes |
| a new method of `Api` | yes, once the page is reloaded; its TypeScript types at once |
| a file that does not parse | said, and the code before goes on |
| the fields of a dataclass, a pydantic model (the stage file's, `core/stage.py`) or an Enum | no: start the app again |
| `__init__` | for the objects made from then on |
| a loop or a generator that is running | when it is called again; the functions it calls, at once |
| a decorator added or taken out | yes, but the next changes to that function may not follow |

`ACRMG_GUI_DEBUG=1` in the environment opens the web inspector. The page works only in the app's window: a browser has no
Python to call.

## What is where

| Path | Content |
|---|---|
| `index.html` | the page's markup, its English text marked with `data-i18n` |
| `src/main.js` | the entry: loads the styles and starts each script |
| `src/*.js` | the page's scripts; the top of `app.js` lists them |
| `src/api/` | the calls to Python; `api.gen.ts` is generated |
| `src/vue/` | Vue and Vuetify, for new parts of the page |
| `public/locales/` | the app's text ([Translating the app](../CONTRIBUTING.md#translating-the-app)) |
| `licences/` | the licence of a package that comes without its text |

## Modules: what goes in `init()`

The scripts import each other both ways, so one may load before another that it imports. At the top level of a script,
only define things. Whatever uses another script right away (an event listener, a map layer, `onLanguage(...)`) goes in
its `init()`:

```js
import { map } from "./app.js";
import { updateTools } from "./view.js";

export const ruler = { on: false };

export function init() {
  map.on("click", updateTools);
}
```

`main.js` runs each `init()`, in an order that matters: a later one builds on the earlier ones. Add a new script's there.
Code inside a function that runs later can use any import. `tests/test_page_loads.py` loads the built page in Chrome and
fails when a script breaks this.

## Calling Python

Every public method of `Api` (`src/acr_map_generator/gui/api.py`) can be called, once pywebview is ready: both ways below
wait for it, and throw when Python answers `{"error": ...}`.

- In TypeScript, `call` from `src/api/client.ts`, with the types of the arguments and of the answer:
  `const { stages } = await call("outlines")`.
- In the page's scripts, `api` from `src/helpers.js`, which also shows that the app is busy.

The types come from Python: `api.py`'s annotations, and the shapes in `gui/api_types.py`. With `--dev`,
`src/api/api.gen.ts` is written again as either is saved. Otherwise, after a change to them, run at the root of the
repository:

```
uv run python scripts/make_api_types.py
```

## A Vue component

`src/vue/StageNames.vue`; Vuetify's components need no import:

```vue
<script setup lang="ts">
import { onMounted, ref } from "vue";
import { call } from "../api/client";

const names = ref<string[]>([]);
onMounted(async () => {
  names.value = (await call("outlines")).stages.map((stage) => stage.label);
});
</script>

<template>
  <v-chip v-for="name in names" :key="name">{{ name }}</v-chip>
</template>
```

Shown in an element of the page, from one of its scripts:

```js
const [{ mountVue }, { default: StageNames }] = await Promise.all([import("./vue/mount"), import("./vue/StageNames.vue")]);
const app = mountVue(StageNames, element); // app.unmount() takes it out
```

Import both this way, when they are needed: Vuetify's styles apply to the whole page once loaded.

## Tests

A test is a `*.test.ts` file beside what it tests: `src/api/client.test.ts` for plain code, `src/vue/mount.test.ts` for a
component. One that needs a page starts with `// @vitest-environment happy-dom`.
