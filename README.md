# Return Evidence Integrity Engine

**Risk-scores the photo a customer sends with an e-commerce return claim, so merchants know which refunds to approve and which to look at closely.**

**[▶ Live demo](https://ronitjaiswal1.github.io/return-evidence-integrity-engine/)**: runs fully in your browser. The real Python backend runs in a Web Worker via [Pyodide](https://pyodide.org), with no server and no sign-up. The first load takes about 30 s.

[![CI](https://github.com/Ronitjaiswal1/return-evidence-integrity-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/Ronitjaiswal1/return-evidence-integrity-engine/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![Tests](https://img.shields.io/badge/tests-366%20passing-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)

<p align="center">
  <img src="docs/images/demo.gif" width="800" alt="Running the HIGH, LOW and MEDIUM demo scenarios: each creates a claim, uploads a photo, runs five signals and shows the risk tier, recommended action and merchant impact">
</p>

## The problem

Return abuse is a real and growing cost for online retailers. A common pattern is a refund
claim backed by a photo that doesn't prove anything: a picture of a different product, an image
downloaded from the internet, a photo already used for an earlier claim, or one that has been edited.
Reviewing every claim by hand is slow and expensive; approving everything is costly.

This engine checks the evidence photo automatically and gives the merchant a transparent,
explainable risk score with a recommended action. **It supports human review; it never makes a fraud
determination and never auto-denies a refund.**

## What it does

Upload a photo against a return claim and five independent signals run on it:

| Signal | What it checks | How |
|---|---|---|
| **Evidence quality** | Is the photo usable at all? | Resolution + Laplacian-variance sharpness |
| **Evidence reuse** | Was this photo already used on another claim? | 64-bit perceptual hash (DCT pHash) + SHA-256, Hamming-distance matching |
| **Product / SKU consistency** | Does the photo show the product that was ordered? | Colour/shape feature vector vs. the catalog reference image, cosine similarity |
| **Claim / evidence consistency** | Does the photo support the stated reason (damaged, wrong item...)? | Rule-based claim taxonomy built on the other signals |
| **Digital evidence integrity** | Are there signs of editing or splicing? | Error Level Analysis, per-region noise consistency, JPEG quantization tables, EXIF anomalies |

A **risk aggregator** combines them into an **Evidence Integrity Score (0–100)**, a **LOW / MEDIUM / HIGH
tier**, a **recommended action** (auto-approve, manual review, or hold and request more evidence) and
the **key factors** behind it. A **merchant-economics layer** then estimates what is at stake: exposure,
avoidable loss, review cost and expected net savings.

| LOW: genuine claim | MEDIUM: blurry look-alike | HIGH: wrong product |
|---|---|---|
| <img src="docs/images/risk-low.png" width="270" alt="LOW tier result: score 82, auto approve"> | <img src="docs/images/risk-medium.png" width="270" alt="MEDIUM tier result: score 77, manual review"> | <img src="docs/images/risk-high.png" width="270" alt="HIGH tier result: score 54, hold and request more evidence"> |

## Try it

The [live demo](https://ronitjaiswal1.github.io/return-evidence-integrity-engine/) has three one-click scenarios. Each runs the real pipeline (create claim → upload photo →
five signals → aggregation → economics) on a demo catalog photo:

| Scenario | Claim | Photo sent | Result |
|---|---|---|---|
| Genuine defect | Defective shoe, ₹2,000 | The correct shoe | **82/100 · LOW · Auto-approve** |
| Blurry look-alike | Defective backpack, ₹1,800 | Small, low-res photo of similar headphones | **77/100 · MEDIUM · Manual review** |
| Wrong product | Wrong shoe received, ₹5,000 | A coffee maker | **54/100 · HIGH · Hold, request more evidence** |

Run the same scenario twice and the evidence-reuse signal catches the recycled photo. In the live demo
everything stays in your own browser tab, so you never see anyone else's uploads.

### How the live demo runs without a server

The GitHub Pages build (`VITE_RUNTIME=browser`) loads [Pyodide](https://pyodide.org) (CPython compiled to
WebAssembly) in a Web Worker. It mounts the unmodified `backend/app` package and sends every API call to
the real FastAPI app in-process ([`backend/app/browser_runtime.py`](backend/app/browser_runtime.py)). The
same routes, signals, aggregator and economics code run as in Docker; only the transport changes, from
HTTP to an in-memory ASGI call. Pyodide has no threads, so FastAPI's threadpool calls run inline. SQLite
and uploaded files live in the worker's in-memory filesystem and are cleared when you close the tab.
[`test_browser_runtime.py`](backend/tests/api/test_browser_runtime.py) checks in CI that the browser path
gives exactly the same score, tier, action and economics as the HTTP API for all three scenarios.

## Engineering highlights

- **Explainable by design.** Every signal returns a status, a score, a plain-English explanation and its
  model version. The aggregator's weights and thresholds are versioned config, and each one is labelled
  with how it was chosen (engineering assumption vs. calibrated on development data).
- **Honest evaluation.** A 26-case scenario dataset with a **frozen, SHA-256-verified holdout** that CI
  re-checks on every run, so a holdout case can't be quietly edited. Metrics report `NOT_AVAILABLE`
  rather than inventing a number when there are no labels. Its first run surfaced a real false positive,
  which is documented instead of hidden.
- **Red-team tests** that try to game the aggregator and the signals.
- **Safe handling of untrusted uploads.** Type and size limits, decompression-bomb guards, server-generated
  storage paths (no path traversal), atomic writes, and no filesystem details in API responses.
- **Workspace isolation.** An `X-Workspace-Id` header scopes claim lists and reuse matching, so one shared
  deployment can serve many users. This is the same shape as per-merchant tenancy.
- **Production packaging.** One Docker image: FastAPI serves the API and the built React app from one
  origin. GitHub Actions runs the tests, builds and smoke-tests the image, and deploys to Hugging Face
  Spaces on every green push to `main`.

## Architecture

```
React + TypeScript (Vite)  ──HTTP──▶  FastAPI
                                       ├─ upload validation + preprocessing (Pillow, NumPy)
                                       ├─ 5 signals ─────────────▶ risk aggregator ──▶ merchant economics
                                       ├─ SQLAlchemy (SQLite locally; Postgres-ready via DATABASE_URL)
                                       └─ evaluation harness (frozen holdout, metrics, reports)
```

| Path | Contents |
|---|---|
| `backend/app/signals/` | The five signals |
| `backend/app/imaging/` | Validation, preprocessing, pHash, forensic and product features |
| `backend/app/aggregation/` | Score, tier and recommended-action logic + versioned config |
| `backend/app/economics/` | Merchant-impact calculator |
| `backend/evaluation/` | Scenario dataset, frozen holdout manifest, harness, metrics |
| `backend/tests/` | Unit, API, evaluation, aggregation, economics and red-team tests |
| `frontend/src/` | Dashboard, claim flow, one-click demo scenarios |

Design documents: [ARCHITECTURE.md](ARCHITECTURE.md) · [RISK_REGISTER.md](RISK_REGISTER.md) ·
[PROJECT_STATE.md](PROJECT_STATE.md) · [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) ·
[TODO.md](TODO.md) · [signal-by-signal technical details](docs/TECHNICAL_DETAILS.md)

## Run it locally

**With Docker** (one command, everything on one port):

```bash
docker build -t rei .
docker run -p 7860:7860 rei
# open http://localhost:7860
```

**Without Docker** (two terminals; needs Python 3.11+ and Node 18+):

```bash
# backend -> http://localhost:8000  (API docs at /docs)
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# frontend -> http://localhost:5173
cd frontend
npm install
npm run dev
```

**Tests:**

```bash
cd backend && pytest               # 352 tests
cd frontend && npm test            # 10 tests
cd backend && python -m evaluation.run   # regenerate the evaluation report
```

## Limitations

- All evaluation data is **synthetic and controlled**. There is no public labelled return-fraud dataset,
  so the metrics show the pipeline does what it was designed to do. They are **not** a measure of
  real-world fraud detection.
- Thresholds and economics parameters are documented engineering baselines, not values fitted to real
  merchant outcomes.
- The integrity signal is classical forensics. It cannot detect a clean, fully AI-generated image.
- The demo catalog is five generated product images. The live demo keeps claims and reuse history only
  for the open browser tab.
- The live demo runs on Pyodide's builds of NumPy and Pillow, which are a few minor versions newer than
  the ones pinned for the server (`backend/requirements.txt`). CI checks score parity in CPython with the
  same code path. A headless-browser run of the three scenarios gave the same 82 / 77 / 54 as the
  server.

The full list is in [docs/TECHNICAL_DETAILS.md](docs/TECHNICAL_DETAILS.md#what-this-build-deliberately-does-not-do)
and [RISK_REGISTER.md](RISK_REGISTER.md).

## License

[MIT](LICENSE)
