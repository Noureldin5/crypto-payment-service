"""End-to-end Selenium tests for the payment SEQUENCE FLOW.

Each test follows the sequence diagram (docs/diagrams/2_sequence.png):
  Shop -> API -> [1] wallet exists? -> [2] ABC client data -> [3] balance -> [4] transfer -> [5] confirm
Test case IDs (TC-xx) match docs/TEST_CASES.md.
"""
import uuid

import pytest
from selenium.webdriver.support.ui import WebDriverWait

DONE, FAIL, WAIT, PENDING = "done", "fail", "wait", "pending"
SMALL = "0.01"  # small amounts so the demo balances last many runs


# ---------------- smoke ----------------

@pytest.mark.smoke
def test_tc01_dashboard_loads_and_api_online(dashboard):
    """TC-01: dashboard opens, health check is green, form has defaults."""
    assert "CryptoPay" in dashboard.driver.title
    assert "API online" in dashboard.driver.find_element(*dashboard.HEALTH).text
    assert dashboard.driver.find_element(*dashboard.API_KEY).get_attribute("value") == "shop-secret"
    assert not dashboard.result_visible()


@pytest.mark.smoke
def test_tc02_api_docs_link(dashboard):
    """TC-02: 'API docs' link opens Swagger UI in a new tab."""
    driver = dashboard.driver
    main = driver.current_window_handle
    driver.find_element(*dashboard.DOCS_LINK).click()
    WebDriverWait(driver, 10).until(lambda d: len(d.window_handles) > 1)
    driver.switch_to.window([h for h in driver.window_handles if h != main][0])
    WebDriverWait(driver, 15).until(lambda d: "Swagger" in d.title or "Crypto Payment Service" in d.title)
    assert driver.current_url.endswith("/docs")
    driver.close()
    driver.switch_to.window(main)


# ---------------- happy path ----------------

@pytest.mark.flow
def test_tc03_successful_payment_full_sequence(dashboard, api):
    """TC-03: client 1 pays -> steps 1-4 done -> PROCESSING -> SUCCESS after a block."""
    before = dashboard.stats()
    pid = dashboard.pay("1", SMALL, "Order E2E-success")

    # steps 1-4 of the sequence are done immediately
    assert dashboard.step_states()[:4] == [DONE, DONE, DONE, DONE]
    assert dashboard.result_status() in ("PROCESSING", "SUCCESS")
    assert "tx:" in dashboard.result_meta()

    # step 5: the dashboard keeps polling and flips to SUCCESS without a reload
    assert dashboard.wait_for_result_status("SUCCESS", timeout=40) == "SUCCESS"
    assert dashboard.step_states() == [DONE] * 5

    row = dashboard.wait_for_row(pid, status="SUCCESS")
    assert row.client == "1" and row.amount == "0.01 BTC" and row.reason == ""
    assert int(dashboard.stats()["ok"]) >= int(before["ok"]) + 1

    # UI matches the backend
    body = api.get(f"/payments/{pid}").json()
    assert body["status"] == "SUCCESS" and body["confirmations"] >= 1 and body["tx_id"]


# ---------------- failure branches of the sequence ----------------

@pytest.mark.flow
@pytest.mark.negative
@pytest.mark.parametrize(
    "tc, client_id, amount, reason, expected_steps",
    [
        ("TC-04", "4", SMALL, "WALLET_NOT_FOUND", [FAIL, PENDING, PENDING, PENDING, PENDING]),
        ("TC-05", "3", SMALL, "CLIENT_BLOCKED", [DONE, FAIL, PENDING, PENDING, PENDING]),
        ("TC-06", "2", "1", "INSUFFICIENT_FUNDS", [DONE, DONE, FAIL, PENDING, PENDING]),
    ],
    ids=["TC-04_no_wallet", "TC-05_blocked_client", "TC-06_insufficient_funds"],
)
def test_failed_payment_stops_at_the_right_step(dashboard, api, tc, client_id, amount, reason,
                                                expected_steps):
    """TC-04..06: each failure stops the sequence at its step and moves no money."""
    pid = dashboard.pay(client_id, amount, f"Order {tc}")

    assert dashboard.result_status() == "FAILED"
    assert dashboard.step_states() == expected_steps
    failed_step = next(s for s in dashboard.steps() if s.state == FAIL)
    assert reason in failed_step.text
    assert "tx:" not in dashboard.result_meta()  # no transaction was created

    row = dashboard.wait_for_row(pid, status="FAILED")
    assert row.reason == reason

    body = api.get(f"/payments/{pid}").json()
    assert body["status"] == "FAILED" and body["failure_reason"] == reason and body["tx_id"] is None


# ---------------- input validation / security ----------------

@pytest.mark.negative
def test_tc07_invalid_api_key_is_rejected(dashboard):
    """TC-07: wrong merchant key -> 'Invalid API key', no payment created."""
    rows_before = len(dashboard.rows())
    dashboard.fill_payment("1", SMALL, "should not be created", api_key="wrong-key").submit()
    dashboard.wait_for_form_error("Invalid API key")
    assert not dashboard.result_visible()
    assert len(dashboard.rows()) <= rows_before  # table can't load with a bad key either


@pytest.mark.negative
@pytest.mark.parametrize("amount", ["0", "-1", ""], ids=["zero", "negative", "empty"])
def test_tc08_invalid_amount_is_blocked(dashboard, amount):
    """TC-08: amount must be > 0; the browser refuses to submit the form."""
    dashboard.fill_payment("1", amount)
    assert dashboard.amount_is_valid() is False
    dashboard.submit()
    assert not dashboard.result_visible()


# ---------------- dashboard behaviour ----------------

@pytest.mark.flow
def test_tc09_payment_created_by_another_service_appears_live(dashboard, api):
    """TC-09: a payment made via the REST API (another service) shows up without reload."""
    r = api.post("/payments", json={"client_id": "4", "amount": SMALL, "description": "from API"})
    pid = r.json()["id"]
    row = dashboard.wait_for_row(pid, timeout=12)  # auto-refresh is every 5 s
    assert row.status == "FAILED" and row.reason == "WALLET_NOT_FOUND"


@pytest.mark.flow
def test_tc10_idempotent_request_is_charged_once(dashboard, api):
    """TC-10: same Idempotency-Key twice -> one payment, one row in the dashboard."""
    key = f"e2e-{uuid.uuid4()}"
    first = api.post("/payments", headers={"Idempotency-Key": key},
                     json={"client_id": "1", "amount": SMALL, "description": "idempotency"}).json()
    second = api.post("/payments", headers={"Idempotency-Key": key},
                      json={"client_id": "1", "amount": SMALL, "description": "idempotency"}).json()
    assert first["id"] == second["id"]

    dashboard.wait_for_row(first["id"], timeout=12)
    assert sum(1 for r in dashboard.rows() if r.payment_id == first["id"]) == 1


@pytest.mark.flow
def test_tc11_stats_update_after_payments(dashboard):
    """TC-11: counters reflect a new failed payment."""
    before = dashboard.stats()
    dashboard.pay("2", "1", "stats check")  # always fails: insufficient funds
    WebDriverWait(dashboard.driver, 12).until(
        lambda d: int(dashboard.stats()["failed"]) >= int(before["failed"]) + 1)
    after = dashboard.stats()
    assert int(after["total"]) >= int(before["total"]) + 1



def _btc(text: str) -> float:
    return float(text.replace("BTC", "").replace(",", "").strip())


@pytest.mark.smoke
def test_tc12_wallets_panel_shows_every_client(dashboard):
    """TC-12: the wallets panel lists all ABC clients; client 4 has no wallet and no top-up button."""
    balances = dashboard.wait_for_clients()
    assert {"1", "2", "3", "4"} <= set(balances)
    assert balances["4"] == "—" and not dashboard.has_top_up_button("4")
    assert _btc(balances["1"]) > 0


@pytest.mark.flow
def test_tc13_top_up_lets_a_low_balance_client_pay(dashboard):
    """TC-13: top up client 2, the balance rises by 1 BTC and a payment it couldn't afford succeeds."""
    before = _btc(dashboard.wait_for_clients()["2"])
    dashboard.top_up("2")
    WebDriverWait(dashboard.driver, 15).until(
        lambda d: _btc(dashboard.client_balances()["2"]) >= before + 0.99)
    # pay more than the old balance; leaves ~0.5 BTC so TC-06/TC-11 (client 2 pays 1 BTC) still fail on reruns
    amount = f"{before + 0.5:.8f}".rstrip("0").rstrip(".")
    dashboard.pay("2", amount, "after top-up")
    assert dashboard.wait_for_result_status("PROCESSING", "SUCCESS", timeout=15) in ("PROCESSING", "SUCCESS")
