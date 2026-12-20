# Test Strategy: Crypto Payment Service

**Project:** CryptoPay, a Stripe-like crypto payment service · **Author:** Noureldin, COMSE-23 · **Version:** 1.0 (final)

## 1. Purpose
This strategy explains **what** we test, **how**, **with which tools**, and **when we consider the product ready**.
The main focus is the **payment sequence flow** (see `docs/diagrams/2_sequence.png`), tested end-to-end through the
web dashboard with **Selenium WebDriver**.

## 2. Scope

| In scope | Out of scope |
|---|---|
| Payment sequence: wallet check → ABC client data → balance → transfer → confirmation | Real Bitcoin mainnet / real money |
| All failure branches (no wallet, blocked client, insufficient funds) | Load / stress testing (planned, see §10) |
| Dashboard UI: form, flow panel, payments table, counters, auto-refresh | Cross-browser (Firefox/Safari): Chrome only |
| REST API contract (status codes, JSON fields) | Mobile layouts |
| Security basics: API key check, input validation | Penetration testing |
| Idempotency (no double charge) | Refunds (not implemented yet) |

## 3. Test levels (test pyramid)

| Level | What | Tool | Where | Count |
|---|---|---|---|---|
| **Unit** | Domain state machine, PaymentService and ClientService logic with fake wallet/ABC | pytest | `tests/test_payment_service.py`, `tests/test_client_service.py` | 16 |
| **Integration** | Bitcoin Core adapter against a fake JSON-RPC server | pytest + httpx MockTransport | `tests/test_bitcoin_adapter.py` | 10 |
| **API** | HTTP endpoints, status codes, auth, validation | pytest + FastAPI TestClient | `tests/test_api.py` | 13 |
| **E2E / UI** | Full sequence flow through the browser against the running system | **Selenium 4 + pytest** | `e2e/test_payment_flow.py` | 15 |

Many fast unit tests at the bottom and fewer, slower UI tests at the top. The UI tests cover the **user-visible sequence flow**,
and the unit tests cover the logic in detail.

## 4. Approach
- **Black-box, requirement-based:** every functional requirement (FR-x in `REQUIREMENTS.md`) has at least one test case. See the traceability matrix in `TEST_CASES.md`.
- **Sequence-flow based:** one happy-path test walks all 5 steps of the sequence diagram. One test per failure branch checks that the flow **stops at the correct step** and that **no money moves**.
- **Risk-based priority:** payment correctness and "no double charge" are P1, UI details are P3.
- **Cross-layer checks:** after a UI action, the test also calls the REST API to confirm the backend agrees with what the UI shows.
- **Page Object Model (POM):** `e2e/pages/dashboard_page.py` holds all locators and page actions; tests read like scenarios. If the HTML changes, only the page object changes.
- **Stable locators:** `id` and `data-testid` / `data-step` / `data-state` attributes, never fragile XPath on styling.
- **Explicit waits only** (`WebDriverWait`), no `sleep`. The page refreshes every 5 s, so table and result reads are done in a single JavaScript snapshot to avoid stale elements.

## 5. Test environment

| Environment | How | Used for |
|---|---|---|
| Local, full stack | `docker compose up -d --build` (API + Postgres + Bitcoin Core regtest + ABC + miner) | Main E2E run, real wallet |
| Local, light | `WALLET_BACKEND=memory EMBED_ABC=true uvicorn app.main:app` | Fast runs, CI |
| Cloud | Railway / Render (`Dockerfile.single`) | Smoke + flow tests against the deployed URL |

The target is chosen with `E2E_BASE_URL`, so the **same tests run locally and against the deployed server**.
Browser: Google Chrome (headless by default, `E2E_HEADLESS=0` to watch).

## 6. Test data
Fixed demo clients from the ABC mock and seeded wallets:

| Client | Wallet | Balance | ABC status | Used by |
|---|---|---|---|---|
| 1 | yes | 5 BTC | ACTIVE | happy path (pays 0.01 BTC per run so balance lasts) |
| 2 | yes | 0.1 BTC | ACTIVE | insufficient funds (asks 1 BTC) |
| 3 | yes | 10 BTC | BLOCKED | blocked client |
| 4 | no | – | ACTIVE | wallet not found |

Tests never depend on an empty database. They find "their" payment by its ID and compare counters before and after.

## 7. Entry and exit criteria
**Entry:** the app is deployed and `/health` returns 200 (the suite checks this first and stops with a clear message otherwise); the unit tests pass.

**Exit (ready to release):**
- 100% of P1 and P2 test cases pass
- No open defects of severity Critical or High
- E2E suite passes 3 runs in a row (no flaky tests)

## 8. Defect management
Defects are logged as GitHub Issues with steps, expected vs actual, a screenshot, and severity (Critical / High / Medium / Low).
Failed Selenium tests save a **screenshot automatically** into the HTML report.

**Defects found by this suite (examples):**

| ID | Found by | Description | Severity | Status |
|---|---|---|---|---|
| BUG-01 | TC-11 | Dashboard counters were calculated from the last 50 payments only, so they stopped changing after 50 payments | Medium | **Fixed**: new `GET /payments/summary` endpoint, counters computed in the database |
| BUG-02 | TC-10 (flaky run) | Test read table rows while the page was re-rendering (stale element) | Low (test code) | **Fixed**: atomic JS snapshot in the page object |
| BUG-03 | Manual / midterm | Miner container command was split over several YAML lines, so payments stayed PROCESSING | High | **Fixed** in `docker-compose.yml` |
| BUG-04 | TC-06 after TC-13 | Topping up client 2 made the "insufficient funds" case pass on the next run (tests shared wallet state) | Medium (test code) | **Fixed**: TC-13 spends the top-up back down to about 0.5 BTC, so the suite passes when run twice against the same server |

## 9. Reporting
- Console summary from pytest
- **HTML report** with pass/fail per test case and embedded failure screenshots: `pytest e2e --html=e2e/reports/report.html --self-contained-html`
- CI: GitHub Actions runs unit and Selenium tests on every push (`.github/workflows/tests.yml`)

## 10. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Blockchain confirmation takes time | Flaky happy-path test | Wait up to 40 s with an explicit wait for SUCCESS |
| UI auto-refresh re-renders elements | Stale element errors | Single JS snapshot reads in the page object |
| Free cloud host sleeps | First request slow / test start fails | Health check waits up to 60 s before tests start |
| Shared database between runs | Tests affect each other | Each test tracks its own payment ID; small amounts |
| Chrome / driver version mismatch | Suite can't start | Selenium Manager downloads the matching driver automatically |

**Future:** load testing with Locust (100 concurrent payments), Firefox in CI, visual regression screenshots.

## 11. Tools
Python 3.12 · pytest 8 · Selenium 4 (Selenium Manager) · pytest-html · httpx · Google Chrome · Docker Compose · GitHub Actions
