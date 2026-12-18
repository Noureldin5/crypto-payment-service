"""Selenium test setup.

Configuration (environment variables):
  E2E_BASE_URL       app under test (default http://localhost:8000)
  E2E_API_KEY        merchant key used by the dashboard (default shop-secret)
  E2E_HEADLESS       1 = no browser window (default), 0 = watch the browser
  E2E_CHROMEDRIVER   optional path to chromedriver (Selenium Manager finds it otherwise)
  E2E_CHROME_BINARY  optional path to the Chrome binary
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pages.dashboard_page import DashboardPage  # noqa: E402

BASE_URL = os.getenv("E2E_BASE_URL", "http://localhost:8000").rstrip("/")
API_KEY = os.getenv("E2E_API_KEY", "shop-secret")
SCREENSHOTS = Path(__file__).parent / "reports" / "screenshots"


def pytest_configure(config):
    config.addinivalue_line("markers", "smoke: fast checks that the app is up")
    config.addinivalue_line("markers", "flow: payment sequence-flow scenarios")
    config.addinivalue_line("markers", "negative: invalid input / failure scenarios")


@pytest.fixture(scope="session", autouse=True)
def app_is_up():
    """Fail fast with a clear message if the app isn't running."""
    try:
        httpx.get(BASE_URL + "/health", timeout=60).raise_for_status()  # 60s: free hosts wake up slowly
    except Exception as exc:
        pytest.exit(f"App not reachable at {BASE_URL} ({exc}). Start it or set E2E_BASE_URL.", 2)


@pytest.fixture(scope="session")
def driver():
    opts = Options()
    if os.getenv("E2E_HEADLESS", "1") != "0":
        opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1366,900")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    if os.getenv("E2E_CHROME_BINARY"):
        opts.binary_location = os.environ["E2E_CHROME_BINARY"]
    service = None
    if os.getenv("E2E_CHROMEDRIVER"):
        service = Service(os.environ["E2E_CHROMEDRIVER"],
                          service_args=os.getenv("E2E_CHROMEDRIVER_ARGS", "").split() or None)
    drv = webdriver.Chrome(options=opts, service=service)
    drv.implicitly_wait(0)  # we use explicit waits only
    yield drv
    drv.quit()


@pytest.fixture
def dashboard(driver) -> DashboardPage:
    page = DashboardPage(driver, BASE_URL).open()
    page.wait_until_online()
    return page


@pytest.fixture(scope="session")
def api():
    """Direct REST client, for setup and for cross-checking what the UI shows."""
    with httpx.Client(base_url=BASE_URL, headers={"X-API-Key": API_KEY}, timeout=30) as c:
        yield c


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Save a screenshot when a UI test fails (attached to the HTML report)."""
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" and rep.failed and "dashboard" in item.fixturenames:
        drv = item.funcargs["dashboard"].driver
        SCREENSHOTS.mkdir(parents=True, exist_ok=True)
        path = SCREENSHOTS / f"{item.name}.png"
        drv.save_screenshot(str(path))
        html = item.config.pluginmanager.getplugin("html")
        if html:  # embed the screenshot inside report.html
            extras = getattr(rep, "extras", [])
            extras.append(html.extras.png(drv.get_screenshot_as_base64()))
            rep.extras = extras
