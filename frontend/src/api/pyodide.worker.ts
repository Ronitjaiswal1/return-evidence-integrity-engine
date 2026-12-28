// Runs the real Python backend (FastAPI app, signals, aggregator, economics)
// inside this Web Worker with Pyodide. See backend/app/browser_runtime.py.
//
// Protocol (main thread -> worker):
//   { type: "boot", baseUrl }                       once
//   { type: "request", id, method, path, headers, body }
// Worker -> main thread:
//   { type: "progress", stage } / { type: "ready" } / { type: "boot-error", message }
//   { type: "response", id, status, headers, body } / { type: "request-error", id, message }

export const PYODIDE_VERSION = "0.29.5";
const PYODIDE_INDEX = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

// Packages shipped with the Pyodide distribution (compiled ones included).
const PYODIDE_PACKAGES = [
  "numpy",
  "pillow",
  "pydantic",
  "sqlalchemy",
  "sqlite3",
  "fastapi",
  "micropip",
];

interface PyProxyLike {
  toJs(): unknown[];
  destroy(): void;
}
interface PyodideLike {
  loadPackage(names: string[]): Promise<void>;
  unpackArchive(buffer: ArrayBuffer, format: string, options?: { extractDir?: string }): void;
  runPythonAsync(code: string): Promise<unknown>;
  globals: { get(name: string): (...args: unknown[]) => Promise<PyProxyLike> };
  toPy(value: unknown): unknown;
}

const ctx = globalThis as unknown as {
  postMessage: (message: unknown, transfer?: Transferable[]) => void;
  addEventListener: (type: "message", listener: (event: MessageEvent) => void) => void;
};

let pyodideReady: Promise<PyodideLike> | null = null;

function progress(stage: string) {
  ctx.postMessage({ type: "progress", stage });
}

async function boot(baseUrl: string): Promise<PyodideLike> {
  progress("Downloading the Python runtime (Pyodide)…");
  const mod = (await import(/* @vite-ignore */ `${PYODIDE_INDEX}pyodide.mjs`)) as {
    loadPyodide: (opts: { indexURL: string }) => Promise<PyodideLike>;
  };
  const pyodide = await mod.loadPyodide({ indexURL: PYODIDE_INDEX });

  progress("Loading NumPy, Pillow, SQLAlchemy and FastAPI…");
  await pyodide.loadPackage(PYODIDE_PACKAGES);

  progress("Installing the remaining pure-Python dependencies…");
  const manifest = (await (await fetch(`${baseUrl}py/manifest.json`)).json()) as { wheels: string[] };
  const wheelUrls = manifest.wheels.map((w) => new URL(`${baseUrl}py/wheels/${w}`, self.location.href).href);
  (pyodide as unknown as { globals: { set(k: string, v: unknown): void } }).globals.set(
    "_wheel_urls",
    pyodide.toPy(wheelUrls),
  );
  await pyodide.runPythonAsync(`
import micropip
await micropip.install(list(_wheel_urls), deps=False)
`);

  progress("Loading the evidence engine…");
  const zip = await (await fetch(`${baseUrl}py/backend.zip`)).arrayBuffer();
  pyodide.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/backend" });

  progress("Creating the demo database and catalog…");
  await pyodide.runPythonAsync(`
import sys, json
sys.path.insert(0, "/home/pyodide/backend")
from app import browser_runtime
browser_runtime.boot()

async def _js_handle(method, path, headers_json, body):
    raw = body.to_bytes() if hasattr(body, "to_bytes") else b""  # JS null arrives as JsNull
    status, headers, payload = await browser_runtime.handle(
        method, path, [tuple(h) for h in json.loads(headers_json)], raw
    )
    return [status, json.dumps(headers), payload]
`);
  return pyodide;
}

ctx.addEventListener("message", async (event: MessageEvent) => {
  const msg = event.data as
    | { type: "boot"; baseUrl: string }
    | { type: "request"; id: number; method: string; path: string; headers: [string, string][]; body: ArrayBuffer | null };

  if (msg.type === "boot") {
    if (!pyodideReady) {
      pyodideReady = boot(msg.baseUrl);
      pyodideReady.then(
        () => ctx.postMessage({ type: "ready" }),
        (err: unknown) => ctx.postMessage({ type: "boot-error", message: String(err) }),
      );
    }
    return;
  }

  if (msg.type === "request") {
    try {
      if (!pyodideReady) throw new Error("Python runtime not started");
      const pyodide = await pyodideReady;
      const handle = pyodide.globals.get("_js_handle");
      const body = msg.body ? new Uint8Array(msg.body) : null;
      const result = await handle(msg.method, msg.path, JSON.stringify(msg.headers), body);
      const [status, headersJson, payload] = result.toJs() as [number, string, Uint8Array];
      result.destroy();
      const bytes = payload instanceof Uint8Array ? payload.slice() : new Uint8Array(payload as ArrayLike<number>);
      ctx.postMessage(
        { type: "response", id: msg.id, status, headers: JSON.parse(headersJson), body: bytes.buffer },
        [bytes.buffer],
      );
    } catch (err) {
      ctx.postMessage({ type: "request-error", id: msg.id, message: String(err) });
    }
  }
});
