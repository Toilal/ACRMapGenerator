import type { Api, ApiError } from "./api.gen";
import { bridge } from "./bridge";

declare global {
  interface Window {
    /** A file opened while the app is open (gui/handover.py): true once taken. */
    openHanded?: (path: string) => boolean;
  }
}

export type Answer<K extends keyof Api> = Exclude<Awaited<ReturnType<Api[K]>>, ApiError>;

/** Call Python (gui/api.py). An {"error"} answer is thrown. */
export async function call<K extends keyof Api>(name: K, ...args: Parameters<Api[K]>): Promise<Answer<K>> {
  const api = await bridge;
  const method = api[name] as (...a: Parameters<Api[K]>) => Promise<Answer<K> | ApiError>;
  const answer = await method(...args);
  if (answer !== null && typeof answer === "object" && "error" in answer && typeof answer.error === "string") {
    throw new Error(answer.error);
  }
  return answer as Answer<K>;
}
