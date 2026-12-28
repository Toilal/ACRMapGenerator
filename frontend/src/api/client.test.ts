import { afterEach, beforeEach, expect, test, vi } from "vitest";

let call: typeof import("./client").call;

beforeEach(async () => {
  vi.stubGlobal("window", new EventTarget());
  vi.resetModules();
  ({ call } = await import("./client"));
});
afterEach(() => vi.unstubAllGlobals());

function provide(api: object): void {
  Object.assign(window, { pywebview: { api } });
  window.dispatchEvent(new Event("pywebviewready"));
}

test("passes the arguments and gives the answer", async () => {
  const open_file = vi.fn(async () => ({ name: "a.acrmg" }));
  provide({ open_file });
  expect(await call("open_file", "/a.acrmg")).toEqual({ name: "a.acrmg" });
  expect(open_file).toHaveBeenCalledWith("/a.acrmg");
});

test("an error answer is thrown", async () => {
  provide({ open_file: async () => ({ error: "not a project" }) });
  await expect(call("open_file", "/x")).rejects.toThrow("not a project");
});

test("null is an answer", async () => {
  provide({ choose_file: async () => null });
  expect(await call("choose_file")).toBeNull();
});

test("waits for the event, not for an api still empty", async () => {
  Object.assign(window, { pywebview: { api: {} } });
  const answer = call("choose_file");
  await Promise.resolve();
  provide({ choose_file: async () => "/a.acrmg" });
  expect(await answer).toBe("/a.acrmg");
});
