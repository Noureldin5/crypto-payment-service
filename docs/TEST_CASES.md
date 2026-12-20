# Test Cases: Crypto Payment Service (Selenium E2E)

Automated in `e2e/test_payment_flow.py`. Each test function name contains its TC id.
Priority: **P1** = payment correctness / money, **P2** = important behaviour, **P3** = UI convenience.
Base URL: `E2E_BASE_URL` (default `http://localhost:8000`). Merchant API key: `shop-secret`.

## Sequence-flow map

```
Dashboard ─POST /payments─▶ API ─▶ [1] wallet exists? ─▶ [2] ABC client data ─▶ [3] balance ─▶ [4] transfer ─▶ [5] confirmed
                                     TC-04 fails here     TC-05 fails here       TC-06 fails here   TC-03 passes all 5
```

## Test cases

| ID | Title | Req. | Priority | Preconditions | Steps | Expected result | Automated test |
|---|---|---|---|---|---|---|---|
| **TC-01** | Dashboard loads and API is online | NFR-5 | P2 | App running | 1. Open `/` | Title "CryptoPay"; health shows "API online"; API key prefilled `shop-secret`; result panel hidden | `test_tc01_dashboard_loads_and_api_online` |
| **TC-02** | API docs link opens Swagger | FR-9 | P3 | App running | 1. Open `/` 2. Click "API docs" | New tab opens `/docs` (Swagger UI) | `test_tc02_api_docs_link` |
| **TC-03** | Successful payment: full sequence | FR-1, FR-3…FR-8 | **P1** | Client 1 has wallet, ACTIVE, ≥ 0.01 BTC | 1. Select client 1 2. Amount 0.01 3. Click "Charge client" 4. Wait | Steps 1–4 ✓ immediately; status PROCESSING (or SUCCESS); tx id shown; becomes **SUCCESS** without reload; step 5 ✓; row in table with SUCCESS, client 1, 0.01 BTC; "Successful" counter +1; API `GET /payments/{id}` returns SUCCESS, confirmations ≥ 1 | `test_tc03_successful_payment_full_sequence` |
| **TC-04** | Client without wallet | FR-3 | **P1** | Client 4 has no wallet | 1. Select client 4 2. Amount 0.01 3. Charge | Status **FAILED**; step 1 ✕ "WALLET_NOT_FOUND"; steps 2–5 not run; no tx; table reason WALLET_NOT_FOUND; API agrees, `tx_id = null` | `test_failed_payment_stops_at_the_right_step[TC-04_no_wallet]` |
| **TC-05** | Blocked client (ABC) | FR-4 | **P1** | Client 3 is BLOCKED in ABC | 1. Select client 3 2. Amount 0.01 3. Charge | Status FAILED; step 1 ✓, step 2 ✕ "CLIENT_BLOCKED"; steps 3–5 not run; no money moved | `test_failed_payment_stops_at_the_right_step[TC-05_blocked_client]` |
| **TC-06** | Insufficient funds | FR-5 | **P1** | Client 2 has 0.1 BTC | 1. Select client 2 2. Amount 1 3. Charge | Status FAILED; steps 1–2 ✓, step 3 ✕ "INSUFFICIENT_FUNDS"; steps 4–5 not run; no tx | `test_failed_payment_stops_at_the_right_step[TC-06_insufficient_funds]` |
| **TC-07** | Invalid merchant API key | FR-2 | **P1** | App running | 1. Set API key "wrong-key" 2. Fill client 1, 0.01 3. Charge | Error "Invalid API key"; result panel not shown; no payment created | `test_tc07_invalid_api_key_is_rejected` |
| **TC-08** | Invalid amount (0, negative, empty) | FR-1 | P2 | App running | 1. Enter amount 0 / -1 / empty 2. Charge | Field is invalid (HTML5 validation); form not submitted; no result panel | `test_tc08_invalid_amount_is_blocked[zero/negative/empty]` |
| **TC-09** | Payment from another service appears live | FR-9 | P2 | Dashboard open | 1. Create a payment via REST API (`POST /payments`) 2. Don't reload | Row appears within ≤ 12 s (auto-refresh 5 s) with correct status and reason | `test_tc09_payment_created_by_another_service_appears_live` |
| **TC-10** | Idempotency: no double charge | FR-10 | **P1** | Dashboard open | 1. `POST /payments` with `Idempotency-Key: X` 2. Repeat with same key | Same payment id returned twice; exactly **one** row for that id in the table | `test_tc10_idempotent_request_is_charged_once` |
| **TC-11** | Counters update | FR-9 | P3 | Dashboard open | 1. Note counters 2. Make a failing payment (client 2, 1 BTC) | "Failed" +1 and "Total" +1 without reload (counted over **all** payments) | `test_tc11_stats_update_after_payments` |
| **TC-12** | Wallets panel lists every client | FR-12 | P2 | Dashboard open | 1. Look at the "Client wallets" panel | Clients 1–4 listed; client 1 shows a positive balance; client 4 shows "—" and has no top-up button | `test_tc12_wallets_panel_shows_every_client` |
| **TC-13** | Top-up lets a low-balance client pay | FR-13, FR-5 | **P1** | Dashboard open, faucet enabled | 1. Note client 2's balance B 2. Click "Top up 1 BTC" 3. Pay B + 0.5 BTC from client 2 | Balance becomes B + 1 without reload; the payment is PROCESSING/SUCCESS, not INSUFFICIENT_FUNDS | `test_tc13_top_up_lets_a_low_balance_client_pay` |

**Total: 13 test cases → 15 automated test runs** (TC-08 runs 3 input variants). All pass (see `e2e/reports/report.html`).

## Manual test cases (not automated)

| ID | Title | Steps | Expected | Why manual |
|---|---|---|---|---|
| TC-M1 | Exact balance boundary | Client 2 pays exactly 0.1 BTC | FAILED INSUFFICIENT_FUNDS (real wallet needs a network fee) | Result differs between real wallet and mock |
| TC-M2 | Wallet node down | `docker compose stop bitcoind`, then pay | FAILED WALLET_ERROR, app stays up | Needs to stop a container |
| TC-M3 | ABC service down | `docker compose stop abc-service`, then pay | FAILED CLIENT_SERVICE_UNAVAILABLE | Needs to stop a container |

## Traceability matrix (requirement → test)

| Requirement | Test cases |
|---|---|
| FR-1 Accept payment request | TC-03, TC-08 |
| FR-2 Authenticate caller | TC-07 |
| FR-3 Check wallet exists | TC-03, TC-04 |
| FR-4 Get client data from ABC | TC-03, TC-05, TC-M3 |
| FR-5 Check balance | TC-03, TC-06, TC-M1 |
| FR-6 Transfer to merchant | TC-03 |
| FR-7 Return result | TC-03…TC-06 |
| FR-8 Mark SUCCESS after confirmation | TC-03 |
| FR-9 Read / list payments | TC-02, TC-09, TC-11 |
| FR-10 Idempotency | TC-10 |
| FR-11 Valid state transitions | TC-03…TC-06 (+ unit test `test_state_machine_blocks_illegal_jumps`) |
| FR-12 List clients and wallets | TC-12 (+ `tests/test_client_service.py`) |
| FR-13 Test-network top-up | TC-13 (+ API tests `test_top_up_then_pay`, `test_top_up_errors`) |
| NFR-5 Deployable | TC-01 (run against deployed URL) |
