import logging
import os

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.api.routes import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title="Crypto Payment Service",
    version="1.0.0",
    description="Takes payments from a client's crypto wallet (Bitcoin Core, regtest).",
)
app.include_router(router)

DASHBOARD = Path(__file__).parent / "web" / "index.html"


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard():
    """Simple merchant dashboard (plain HTML + JS, calls the same REST API)."""
    return DASHBOARD.read_text(encoding="utf-8")

# Single-container mode (free hosting): serve the ABC mock under /abc in the same process.
# The payment service still calls it over HTTP through AbcHttpClientDataProvider,
# so the architecture is unchanged; only the packaging differs.
if os.getenv("EMBED_ABC", "").lower() == "true":
    from abc_service.main import app as abc_app

    app.mount("/abc", abc_app)
