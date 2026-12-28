import { useEffect, useState } from "react";
import { startBrowserRuntime, subscribeBootState, type BootState } from "../api/browserRuntime";

/** Live-demo notice: shows Pyodide boot progress, then an honest note on what runs where. */
export default function BrowserRuntimeBanner() {
  const [state, setState] = useState<BootState>({ status: "loading", stage: "Starting…" });

  useEffect(() => {
    startBrowserRuntime();
    return subscribeBootState(setState);
  }, []);

  if (state.status === "error") {
    return (
      <div className="runtime-banner runtime-banner--error" role="alert">
        <strong>The in-browser engine could not start.</strong> {state.message} Try reloading, or run the
        project locally with Docker (see the README).
      </div>
    );
  }

  if (state.status === "loading") {
    return (
      <div className="runtime-banner runtime-banner--loading" role="status" aria-live="polite">
        <span className="runtime-banner__dot" aria-hidden="true" />
        <span>
          <strong>Live demo, starting up.</strong> {state.stage} The first visit downloads about 15 MB; after
          that it is cached.
        </span>
      </div>
    );
  }

  return (
    <div className="runtime-banner" role="note">
      <strong>Live demo, running entirely in your browser.</strong> The real Python backend (FastAPI app,
      all five signals, the aggregator and the economics layer) runs in a Web Worker through Pyodide.
      There is no server, and nothing you upload leaves this tab. Claims and evidence-reuse history last
      only until you close or reload the tab.
    </div>
  );
}
