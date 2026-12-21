# Demo and defense guide

Replace `https://YOUR-APP.onrender.com` with your deployed URL everywhere below.

---

## 1. Ten minutes before you present

1. **Wake the app.** Free hosting sleeps after 15 min idle and takes about a minute to wake.
   Open `https://YOUR-APP.onrender.com/health` and wait for `{"status":"ok"}`.
2. **Run the Selenium suite once against the live app** (section 4). This proves it works
   and leaves fresh data in the dashboard. Do this *before* you click anything in the demo.
3. **Open three tabs:** the dashboard `/`, Swagger `/docs`, and `e2e/reports/report.html`.
4. **Open the repo on GitHub → Actions tab** and check that the latest run is green.

---

## 2. The live demo (about 8 minutes)

Each step has what to click and one line to say.

| # | Click | Say |
|---|---|---|
| 1 | Open the dashboard | "This is the merchant console. A shop calls our API to take a payment from a client's Bitcoin wallet. The dashboard uses the same REST API." |
| 2 | Point at the **Client wallets** panel | "Four demo clients. Status comes from ABC, our client-data service. Balances come live from Bitcoin Core on regtest, a private test blockchain, so no real money." |
| 3 | **New payment:** client 1, 0.5 BTC, **Charge client** | "The service runs four checks: does the client have a wallet, is the client active in ABC, is there enough money, then it transfers to the merchant wallet." |
| 4 | Watch the **Payment flow** timeline | "Steps 1–4 finish at once, so the status is PROCESSING. A block is mined every 10 seconds, and after one confirmation it flips to SUCCESS by itself." |
| 5 | Client 4, 0.1 BTC → Charge | "No wallet, so it stops at step 1 with WALLET_NOT_FOUND and HTTP 402. No money moves." |
| 6 | Client 3 → Charge | "Has money but is BLOCKED in ABC, so it stops at step 2." |
| 7 | Client 2, 1 BTC → Charge | "Only 0.1 BTC, so INSUFFICIENT_FUNDS at step 3." |
| 8 | **Top up 1 BTC** on client 2, then pay 1 BTC again | "On a test network we can fund a wallet. Now the same payment succeeds. On a real network this button is off with `FAUCET_ENABLED=false`." |
| 9 | **Filter** by status *Failed*, then click a row | "Filters run in the database through `GET /payments?status=FAILED`. The drawer shows every field and the step where it stopped." |
| 10 | Swagger → `POST /payments` with header `Idempotency-Key: demo-1`, send it twice | "Same key twice returns the same payment. A retried request never charges the client twice." |
| 11 | Show the counters | "Collected, total, successful and failed are computed in the database over all payments, not just the 50 on screen." |

If something goes wrong live: a payment stuck in PROCESSING means the miner is not running;
`WALLET_ERROR` on every payment means Bitcoin Core is not seeded. On Render, a redeploy fixes both.

---

## 3. What we used and why

| Part | Choice | Why |
|---|---|---|
| API | **FastAPI** (Python 3.12) | Validation with Pydantic, automatic Swagger at `/docs` |
| Wallet | **Bitcoin Core** on regtest, JSON-RPC | Real open-source wallet software, private test chain, free coins |
| Client data | **ABC mock service** (FastAPI) | Stands in for another team's CRM/KYC service, called over HTTP |
| Database | **PostgreSQL** (SQLite in tests and single-container mode), SQLAlchemy | Payments and their status; money stored as `NUMERIC(18,8)` |
| Dashboard | Plain HTML + JS, no framework | Calls the same REST API as any shop would |
| Packaging | **Docker Compose** (5 containers) or `Dockerfile.single` (one container for free hosting) | Same code, two ways to ship it |
| Tests | **pytest**, **Selenium 4** with the Page Object pattern, GitHub Actions | Test pyramid: 39 fast unit/API tests, 15 browser runs on every push |

**Architecture in one sentence:** hexagonal (ports and adapters). `PaymentService` only knows
interfaces (`WalletProvider`, `ClientDataProvider`, `PaymentRepository`, `TestFaucet`), and
`container.py` is the one place that picks Bitcoin Core, HTTP and Postgres.

**Patterns to name:** Adapter, Repository, Strategy (Bitcoin or in-memory wallet),
Dependency Injection, State machine (`ALLOWED_TRANSITIONS`), Idempotency key, Page Object (tests).

**Scaling in one sentence:** the API is stateless, so you add API containers behind a load
balancer; the next steps are a queue with workers for the payment steps and a background job
for confirmations.

Longer answers to likely questions are in [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 4. Running the tests

### One-time setup (on your laptop)

```bash
cd crypto-payment-service
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r e2e/requirements-e2e.txt
```

You need Google Chrome or Chromium installed. Selenium downloads the matching driver itself.

### Unit and API tests (no app needed, about 1 second)

```bash
pytest -q
```

Expect `39 passed`.

### Selenium tests against the deployed app

```bash
E2E_BASE_URL=https://YOUR-APP.onrender.com pytest e2e -v
```

Expect `15 passed` in about 30 seconds (longer if the app was asleep).

### Watch the browser click through (best for the defense)

```bash
E2E_HEADLESS=0 E2E_BASE_URL=https://YOUR-APP.onrender.com pytest e2e -v
```

### HTML report to show the examiner

```bash
E2E_BASE_URL=https://YOUR-APP.onrender.com pytest e2e --html=e2e/reports/report.html --self-contained-html
```

Open `e2e/reports/report.html`. Failed tests include a screenshot.

### Run only some tests

```bash
pytest e2e -v -m smoke          # fast checks: page loads, docs link, wallets panel
pytest e2e -v -m flow           # payment sequence scenarios
pytest e2e -v -m negative       # failures and invalid input
pytest e2e -v -k tc13           # one test case by id
```

Add `E2E_BASE_URL=...` in front of each to run them against the deployed app.

### Against a local copy instead

```bash
docker compose up -d --build
docker compose exec api python -m scripts.seed_regtest
pytest e2e -v                   # defaults to http://localhost:8000
```

### What the 15 runs cover

| Test case | Checks |
|---|---|
| TC-01, TC-02 | Dashboard loads, API online, Swagger link works |
| TC-03 | Full successful payment: steps 1–4, then SUCCESS after a block |
| TC-04, TC-05, TC-06 | Each failure stops at the right step: no wallet, blocked, no money |
| TC-07, TC-08 (×3) | Wrong API key, invalid amounts (0, negative, empty) |
| TC-09 | A payment made by another service appears without reload |
| TC-10 | Idempotency: same key, one charge |
| TC-11 | Counters update |
| TC-12, TC-13 | Wallets panel lists every client; top-up lets a low-balance client pay |

Full table with steps and expected results: [TEST_CASES.md](TEST_CASES.md).
Test levels, tools and bugs found: [TEST_STRATEGY.md](TEST_STRATEGY.md).

### If a test fails on the deployed app

- **TC-06 or TC-11 fail** (client 2 did *not* run out of money): someone topped up client 2
  by hand before the run. Pay client 2 down below 1 BTC in the dashboard, then rerun.
- **Everything fails at start with "App not reachable"**: the app is asleep or the URL is wrong.
  Open `/health` in the browser, wait, rerun.
- **TC-03 times out in PROCESSING**: the miner stopped. Redeploy on Render.
