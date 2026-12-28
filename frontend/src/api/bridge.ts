import type { Api } from "./api.gen";

declare global {
  interface Window {
    pywebview?: { api: Api };
  }
}

/**
 * Python's Api, once it can be called. pywebview sets window.pywebview with an empty api first, then its methods and,
 * with Qt, its channel: only its event says all of it is there. In a module of its own, so that a hot update of another
 * one does not listen again for an event that is past.
 */
export const bridge = new Promise<Api>((resolve) => {
  window.addEventListener("pywebviewready", () => resolve(window.pywebview!.api), { once: true });
});
