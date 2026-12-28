// @vitest-environment happy-dom
import { expect, test } from "vitest";
import { nextTick } from "vue";
import Greeting from "./Greeting.fixture.vue";
import { mountVue } from "./mount";

test("a component of the page, with Vuetify's own", async () => {
  const element = document.createElement("div");
  const app = mountVue(Greeting, element, { name: "SS1" });
  const button = element.querySelector<HTMLButtonElement>("button.v-btn")!;
  expect(button.textContent).toContain("SS1: 0");
  button.click();
  await nextTick();
  expect(button.textContent).toContain("SS1: 1");
  app.unmount();
  expect(element.innerHTML).toBe("");
});
