"""Page Object for the merchant dashboard (Page Object Model pattern).

Tests talk to this class ("pay client 2 with 1 BTC"), never to raw locators.
If the HTML changes, only this file changes (Single Responsibility).
"""
from __future__ import annotations

from dataclasses import dataclass

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait


@dataclass
class Step:
    number: int
    state: str   # "done" | "fail" | "wait" | "pending"
    text: str


@dataclass
class Row:
    payment_id: str
    status: str
    client: str
    amount: str
    reason: str


class DashboardPage:
    # ---- locators (one place to update) ----
    API_KEY = (By.ID, "apiKey")
    CLIENT = (By.ID, "client")
    AMOUNT = (By.ID, "amount")
    DESCRIPTION = (By.ID, "desc")
    PAY_BUTTON = (By.ID, "payBtn")
    FORM_ERROR = (By.ID, "formErr")
    RESULT_PANEL = (By.ID, "result")
    RESULT_STATUS = (By.CSS_SELECTOR, "[data-testid='result-status']")
    RESULT_META = (By.CSS_SELECTOR, "[data-testid='result-meta']")
    STEPS = (By.CSS_SELECTOR, "[data-testid='step']")
    ROWS = (By.CSS_SELECTOR, "[data-testid='payment-row']")
    HEALTH = (By.ID, "healthText")
    DOCS_LINK = (By.LINK_TEXT, "API docs")
    STAT_TOTAL = (By.ID, "sTotal")
    STAT_OK = (By.ID, "sOk")
    STAT_FAILED = (By.ID, "sBad")
    STAT_SUM = (By.ID, "sSum")
    CLIENT_ROWS = (By.CSS_SELECTOR, "[data-testid='client-row']")

    def __init__(self, driver: WebDriver, base_url: str, timeout: float = 10):
        self.driver = driver
        self.base_url = base_url.rstrip("/")
        self.wait = WebDriverWait(driver, timeout)

    # ---- navigation ----
    def open(self) -> "DashboardPage":
        self.driver.get(self.base_url + "/")
        self.wait.until(EC.visibility_of_element_located(self.PAY_BUTTON))
        return self

    def wait_until_online(self) -> None:
        self.wait.until(EC.text_to_be_present_in_element(self.HEALTH, "API online"))

    # ---- actions ----
    def fill_payment(self, client_id: str, amount: str, description: str = "",
                     api_key: str | None = None) -> "DashboardPage":
        if api_key is not None:
            self._type(self.API_KEY, api_key)
        Select(self.driver.find_element(*self.CLIENT)).select_by_value(client_id)
        self._type(self.AMOUNT, amount)
        self._type(self.DESCRIPTION, description)
        return self

    def submit(self) -> None:
        self.driver.find_element(*self.PAY_BUTTON).click()

    def pay(self, client_id: str, amount: str, description: str = "E2E test",
            api_key: str | None = None) -> str:
        """Submit a payment and return the new payment id shown in the result panel."""
        previous = self.current_result_id()
        self.fill_payment(client_id, amount, description, api_key).submit()
        self.wait.until(lambda d: self.current_result_id() not in (None, previous))
        return self.current_result_id()

    # ---- reads ----
    # The result panel and table are re-rendered by the page's 5-second refresh,
    # so every read below is ONE JavaScript call: no "stale element" flakiness.
    def _js(self, script: str):
        return self.driver.execute_script(script)

    def current_result_id(self) -> str | None:
        return self._js("return document.querySelector(\"[data-testid='result-status']\")"
                        "?.dataset.paymentId || null;")

    def result_status(self) -> str:
        return (self._js("return document.querySelector(\"[data-testid='result-status']\")"
                         "?.innerText || '';") or "").strip()

    def result_meta(self) -> str:
        return self._js("return document.querySelector(\"[data-testid='result-meta']\").innerText;")

    def result_visible(self) -> bool:
        return self.driver.find_element(*self.RESULT_PANEL).is_displayed()

    def wait_for_result_status(self, *statuses: str, timeout: float = 10) -> str:
        WebDriverWait(self.driver, timeout).until(lambda d: self.result_status() in statuses)
        return self.result_status()

    def steps(self) -> list[Step]:
        data = self._js("""
            return [...document.querySelectorAll("[data-testid='step']")]
              .map(li => [Number(li.dataset.step), li.dataset.state, li.innerText]);""")
        return [Step(*d) for d in data]

    def step_states(self) -> list[str]:
        return [s.state for s in self.steps()]

    def form_error(self) -> str:
        return self.driver.find_element(*self.FORM_ERROR).text.strip()

    def wait_for_form_error(self, text: str) -> None:
        self.wait.until(EC.text_to_be_present_in_element(self.FORM_ERROR, text))

    def amount_is_valid(self) -> bool:
        """HTML5 validation state of the amount field (browser blocks invalid submits)."""
        return self.driver.execute_script("return arguments[0].checkValidity();",
                                          self.driver.find_element(*self.AMOUNT))

    def rows(self) -> list[Row]:
        """Snapshot of the payments table.

        Read in ONE JavaScript call because the table is re-rendered every 5 s;
        reading cell by cell could hit an element that was just replaced (stale).
        """
        data = self.driver.execute_script("""
            return [...document.querySelectorAll("[data-testid='payment-row']")].map(tr => {
              const c = col => (tr.querySelector(`[data-col='${col}']`)?.innerText || "").trim();
              return [tr.dataset.paymentId, tr.dataset.status, c("client"), c("amount"), c("reason")];
            });""")
        return [Row(*r) for r in data]

    def row(self, payment_id: str) -> Row | None:
        return next((r for r in self.rows() if r.payment_id == payment_id), None)

    def wait_for_row(self, payment_id: str, status: str | None = None, timeout: float = 12) -> Row:
        def found(_):
            r = self.row(payment_id)
            return r if r and (status is None or r.status == status) else False
        return WebDriverWait(self.driver, timeout, poll_frequency=0.5).until(found)

    def stats(self) -> dict[str, str]:
        t = lambda loc: self.driver.find_element(*loc).text.strip()
        return {"total": t(self.STAT_TOTAL), "ok": t(self.STAT_OK),
                "failed": t(self.STAT_FAILED), "sum": t(self.STAT_SUM)}

    # ---- client wallets panel ----
    def client_balances(self) -> dict[str, str]:
        """client id -> balance cell text, e.g. {"1": "5.00 BTC", "4": "—"}. One JS call (panel refreshes)."""
        return self._js("""
            return Object.fromEntries([...document.querySelectorAll("[data-testid='client-row']")]
              .map(tr => [tr.dataset.clientId, tr.querySelector("[data-col='balance']").innerText.trim()]));""")

    def wait_for_clients(self) -> dict[str, str]:
        self.wait.until(lambda d: len(self.client_balances()) > 0)
        return self.client_balances()

    def top_up(self, client_id: str) -> None:
        self.driver.find_element(
            By.CSS_SELECTOR, f"[data-testid='top-up'][data-client-id='{client_id}']").click()

    def has_top_up_button(self, client_id: str) -> bool:
        return bool(self.driver.find_elements(
            By.CSS_SELECTOR, f"[data-testid='top-up'][data-client-id='{client_id}']"))

    # ---- helpers ----
    def _type(self, locator, text: str) -> None:
        el = self.driver.find_element(*locator)
        el.clear()
        if text:
            el.send_keys(text)
