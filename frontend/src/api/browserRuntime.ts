// Browser runtime: every API call is answered by the real Python backend
// running in a Web Worker (Pyodide), instead of an HTTP server. Selected at
// build time with VITE_RUNTIME=browser (the GitHub Pages live demo).

export type BootState =
  | { status: "loading"; stage: string }
  | { status: "ready" }
  | { status: "error"; message: string };

type Pending = { resolve: (r: Response) => void; reject: (e: Error) => void };

let worker: Worker | null = null;
let nextId = 1;
const pending = new Map<number, Pending>();
let state: BootState = { status: "loading", stage: "Starting…" };
const listeners = new Set<(s: BootState) => void>();
let readyResolve: () => void;
let readyReject: (e: Error) => void;
const ready = new Promise<void>((resolve, reject) => {
  readyResolve = resolve;
  readyReject = reject;
});
ready.catch(() => undefined);

function setState(next: BootState) {
  state = next;
  listeners.forEach((l) => l(state));
}

export function subscribeBootState(listener: (s: BootState) => void): () => void {
  listeners.add(listener);
  listener(state);
  return () => listeners.delete(listener);
}

export function startBrowserRuntime(): void {
  if (worker) return;
  worker = new Worker(new URL("./pyodide.worker.ts", import.meta.url), { type: "module" });
  worker.addEventListener("message", (event: MessageEvent) => {
    const msg = event.data;
    if (msg.type === "progress") setState({ status: "loading", stage: msg.stage });
    else if (msg.type === "ready") {
      setState({ status: "ready" });
      readyResolve();
    } else if (msg.type === "boot-error") {
      setState({ status: "error", message: msg.message });
      readyReject(new Error(msg.message));
    } else if (msg.type === "response" || msg.type === "request-error") {
      const p = pending.get(msg.id);
      if (!p) return;
      pending.delete(msg.id);
      if (msg.type === "request-error") p.reject(new Error(msg.message));
      else {
        const noBody = msg.status === 204 || msg.status === 304;
        p.resolve(new Response(noBody ? null : msg.body, { status: msg.status, headers: msg.headers }));
      }
    }
  });
  worker.postMessage({ type: "boot", baseUrl: import.meta.env.BASE_URL });
}

/** fetch()-compatible call into the in-browser backend. */
export async function browserFetch(path: string, init: RequestInit = {}): Promise<Response> {
  startBrowserRuntime();
  // Let the browser serialise the body (JSON string or multipart FormData).
  const request = new Request(`https://browser-demo.invalid${path}`, init);
  const body = init.body != null ? await request.arrayBuffer() : null;
  const headers: [string, string][] = [];
  request.headers.forEach((value, key) => headers.push([key, value]));

  await ready;
  const id = nextId++;
  return new Promise<Response>((resolve, reject) => {
    pending.set(id, { resolve, reject });
    worker!.postMessage(
      { type: "request", id, method: request.method, path, headers, body },
      body ? [body] : [],
    );
  });
}
