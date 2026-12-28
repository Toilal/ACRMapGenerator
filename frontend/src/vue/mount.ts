import "vuetify/styles";
import { type App, type Component, createApp } from "vue";
import { createVuetify } from "vuetify";
import { aliases, mdi } from "vuetify/iconsets/mdi-svg";

/**
 * Show a Vue component, with Vuetify, in an element of the page. Import this module from the component that needs it
 * (`await import("./vue/mount")`), not from main.js: Vuetify's styles apply to the whole page once loaded.
 */
export function mountVue(component: Component, element: Element, props?: Record<string, unknown>): App {
  const app = createApp(component, props);
  app.use(createVuetify({ icons: { defaultSet: "mdi", aliases, sets: { mdi } }, theme: { defaultTheme: "system" } }));
  app.mount(element);
  return app;
}
