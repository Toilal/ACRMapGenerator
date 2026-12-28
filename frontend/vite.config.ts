import { existsSync, readdirSync, readFileSync } from "node:fs";
import vue from "@vitejs/plugin-vue";
import type { Plugin } from "vite";
import vuetify from "vite-plugin-vuetify";
import { defineConfig } from "vitest/config";

/**
 * The licence of each package of the page, in licences/<package>.txt beside it: the app is given away with them. From
 * the package, or from licences/ here for one that comes without its text.
 */
function licences(): Plugin {
  const { dependencies } = JSON.parse(readFileSync("package.json", "utf-8")) as { dependencies: Record<string, string> };
  return {
    name: "licences",
    apply: "build",
    generateBundle() {
      for (const name of Object.keys(dependencies)) {
        const folder = `node_modules/${name}`;
        const own = `licences/${name.replace("/", "-")}.txt`;
        const file = readdirSync(folder).find((f) => /^licen[cs]e/i.test(f));
        if (!file && !existsSync(own)) this.error(`${name} has no licence file: add its text as ${own}`);
        this.emitFile({ type: "asset", fileName: own, source: readFileSync(file ? `${folder}/${file}` : own, "utf-8") });
      }
    },
  };
}

export default defineConfig({
  plugins: [vue(), vuetify({ autoImport: true }), licences()],
  base: "./",
  server: { host: "127.0.0.1", port: 42100, strictPort: true },
  build: {
    outDir: "../src/acr_map_generator/gui/web",
    emptyOutDir: true,
    // light-dark() as it is: rewritten for older browsers, it no longer follows the color-scheme set by theme.js
    target: ["chrome123", "safari17.5"],
    chunkSizeWarningLimit: 2000,
  },
  test: { server: { deps: { inline: ["vuetify"] } } },
});
