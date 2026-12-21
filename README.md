# Crypto Payment Service

A service that other services call to **take a payment from a client's crypto wallet**.
FastAPI + PostgreSQL + **Bitcoin Core** (open-source wallet, regtest) + a mock **ABC** client-data service. Everything runs in Docker.

```
Shop ──POST /payments──▶ Payment Service ──▶ 1. Bitcoin Core: does client have a wallet?
                                          ──▶ 2. ABC: client data (active?)
                                          ──▶ 3. Bitcoin Core: enough balance?
                                          ──▶ 4. Bitcoin Core: send to merchant wallet
      ◀──── SUCCESS / PROCESSING / FAILED + reason
```

- **Demo and defense guide** (what to click, what to say, how to run the tests): [`docs/DEMO.md`](docs/DEMO.md)
- Requirements: [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md)
- Architecture, SOLID and defense Q&A: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- **Test strategy:** [`docs/TEST_STRATEGY.md`](docs/TEST_STRATEGY.md) · **Test cases:** [`docs/TEST_CASES.md`](docs/TEST_CASES.md) · **Selenium tests:** [`e2e/`](e2e)
- Diagrams (PNG + PlantUML source): [`docs/diagrams/`](docs/diagrams)
- **Dashboard:** open `/` in the browser (e.g. http://localhost:8000/) to create payments and watch their status live. Swagger is at `/docs`.

![Dashboard](docs/dashboard.png)

| Context | State |
|---|---|
| ![](docs/diagrams/1_context.png) | ![](docs/diagrams/4_state.png) |

---

## Step 1: Run the tests on your laptop (2 min)

```bash
cd crypto-payment-service
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pytest
pytest -q            # expect: 39 passed
```

## Step 2: Run everything locally with Docker (10 min)

```bash
cp .env.example .env          # optionally change the passwords
docker compose up -d --build  # first build downloads Bitcoin Core (~50 MB)
docker compose ps             # all 5 should be "running"

# create wallets + give test BTC to clients 1,2,3 (run once)
docker compose exec api python -m scripts.seed_regtest

# run the demo scenarios
chmod +x scripts/demo.sh
./scripts/demo.sh
```

Open **http://localhost:8000/docs** for Swagger. Each request needs the header `X-API-Key: shop-secret`.

Demo clients:
| client_id | Wallet | Balance | ABC status | Expected result |
|---|---|---|---|---|
| 1 | yes | 5 BTC | ACTIVE | SUCCESS |
| 2 | yes | 0.1 BTC | ACTIVE | INSUFFICIENT_FUNDS if amount > 0.1 |
| 3 | yes | 10 BTC | BLOCKED | CLIENT_BLOCKED |
| 4 | no | – | ACTIVE | WALLET_NOT_FOUND |

Useful commands:
```bash
docker compose logs -f api                      # watch the 4 steps happen
docker compose exec bitcoind bitcoin-cli -regtest -rpcuser=payuser -rpcpassword=change-me-btc \
  -rpcwallet=merchant getbalance                # money arrived at merchant
docker compose down                             # stop (add -v to wipe data)
```

## Step 3: Push to GitHub

```bash
git init && git add . && git commit -m "Crypto payment service - midterm"
gh repo create crypto-payment-service --public --source=. --push
# or create the repo on github.com and:
# git remote add origin https://github.com/<you>/crypto-payment-service.git && git push -u origin main
```
`.env` is in `.gitignore`, so passwords are not pushed.

## Step 4: Deploy to DigitalOcean (20 min)

1. **Create a Droplet:** Ubuntu 24.04, Basic, Regular, **$6/mo (1 GB)** or $12 (2 GB). Add your SSH key. Copy the IP.
   (GitHub Student Pack gives free DigitalOcean credit.)
2. **SSH in and install Docker:**
   ```bash
   ssh root@YOUR_IP
   curl -fsSL https://get.docker.com | sh
   # 1 GB droplet only: add swap so the build doesn't run out of memory
   fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
   ```
3. **Get the code and start it:**
   ```bash
   git clone https://github.com/<you>/crypto-payment-service.git && cd crypto-payment-service
   cp .env.example .env && nano .env      # change POSTGRES_PASSWORD, BTC_RPC_PASSWORD and the API keys
   docker compose up -d --build
   docker compose exec api python -m scripts.seed_regtest
   ```
4. **Firewall:** only SSH and the API are open.
   ```bash
   ufw allow OpenSSH && ufw allow 8000/tcp && ufw --force enable
   ```
   Docker publishes only port 8000; Bitcoin RPC, Postgres and ABC stay internal.
5. **Test from your laptop:**
   ```bash
   ./scripts/demo.sh http://YOUR_IP:8000
   ```
   Swagger: `http://YOUR_IP:8000/docs`

## Step 4b: Free deploy on Render (no server, no Docker on your side)

`Dockerfile.single` packs **Bitcoin Core + ABC mock + API into one container** (same code, different packaging) so it runs on Render's free tier.

1. Push the repo to GitHub (Step 3).
2. Go to **render.com**, sign up with GitHub, then **New + → Web Service** and pick the `crypto-payment-service` repo.
3. Settings:
   - Language: **Docker**
   - Branch: `main`
   - Dockerfile Path: `./Dockerfile.single` (under *Advanced*)
   - Instance type: **Free**
   - Health Check Path: `/health` (under *Advanced*)
4. Click **Create Web Service**. The first build takes about 5 minutes; when the logs show `starting API`, it's live.
5. Test from your laptop: `./scripts/demo.sh https://YOUR-APP.onrender.com`, or open `https://YOUR-APP.onrender.com/docs`.

Free-tier notes:
- The service **sleeps after 15 min idle** and wakes in about 1 minute. Open `/health` 2–3 minutes before the defense.
- Every wake-up is a fresh start: the test blockchain is re-created and funded, and the payment history resets.
- If Bitcoin Core is too heavy for the free instance (512 MB), add the env var `WALLET_BACKEND=memory` in Render, under **Environment**, to use the mock wallet.

## Step 4c: Deploy on Railway (free plan, no card)

`railway.json` already tells Railway to build `Dockerfile.single` and health-check `/health`.

1. Push to GitHub. On **railway.com**, sign in with GitHub, then **New Project → Deploy from GitHub repo** and pick `crypto-payment-service`.
2. Wait for the build (~5 min). In the service, open **Settings → Networking → Generate Domain**.
3. Open `https://YOUR-APP.up.railway.app/` (dashboard) or `/docs`.
4. Optional: in **Variables**, set `CALLER_API_KEYS`, `BTC_RPC_PASSWORD`, or `WALLET_BACKEND=memory` if the free instance runs out of memory.

Free-plan services sleep when idle and wake on the next request; open the URL a minute before you present.

## Step 5: Selenium end-to-end tests (final project)

The Selenium suite drives the dashboard in Chrome and tests the whole **payment sequence flow**:
success, each failure branch, API key, validation, live refresh, idempotency, counters and the client wallets panel (13 test cases, 15 runs).

```bash
pip install -r e2e/requirements-e2e.txt        # selenium, pytest, pytest-html, httpx
# the app must be running (docker compose up -d), then:
pytest e2e -v                                   # headless Chrome against http://localhost:8000
E2E_HEADLESS=0 pytest e2e -v                    # watch the browser click through
E2E_BASE_URL=http://localhost:8090 pytest e2e   # if your API runs on another port
E2E_BASE_URL=https://YOUR-APP.up.railway.app pytest e2e   # test the deployed version
pytest e2e --html=e2e/reports/report.html --self-contained-html   # HTML report for the defense
```
Selenium Manager downloads the matching ChromeDriver automatically; you only need Google Chrome or Chromium installed.

```
e2e/
  conftest.py              driver setup, config, screenshot on failure
  pages/dashboard_page.py  Page Object (all locators + actions)
  test_payment_flow.py     test cases TC-01 … TC-13
```
`pytest` with no path still runs only the fast unit/API tests (`pytest.ini`).
GitHub Actions runs both on every push (`.github/workflows/tests.yml`).

## Configuration (`.env`)
| Variable | Meaning |
|---|---|
| `WALLET_BACKEND` | `bitcoin` (real Bitcoin Core) or `memory` (fake, no node needed) |
| `REQUIRED_CONFIRMATIONS` | `1` = PROCESSING then SUCCESS after next block; `0` = SUCCESS immediately |
| `CALLER_API_KEYS` | which services may call us, `name:key,name:key` |
| `FAUCET_ENABLED` | `true` (default) shows "Top up 1 BTC" in the dashboard's wallets panel, paid from the regtest `miner` wallet. Set `false` on any real network |

## Troubleshooting
| Problem | Fix |
|---|---|
| `WALLET_ERROR` on every payment | Run the seed script; check `docker compose logs bitcoind` |
| Payment stays `PROCESSING` | Check the miner is running: `docker compose logs miner`; the seed script must have created the `miner` wallet |
| `Fee estimation failed` | `-fallbackfee` must be in the bitcoind command (it is in `docker-compose.yml`) |
| Build fails downloading Bitcoin Core | Check the server's internet access; change `BITCOIN_VERSION` in `bitcoind/Dockerfile` |
| DB password error after changing `.env` | `docker compose down -v` (wipes the DB volume) and start again |

## Project structure
```
app/
  web/            index.html (merchant dashboard, plain HTML + JS)
  api/            routes.py, schemas.py         (HTTP layer)
  services/       payment_service.py            (the 4-step flow)
                  client_service.py             (clients + wallets panel, test top-ups)
  domain/         models.py (Payment + state machine), exceptions.py
  ports/          wallet.py, client_data.py, repository.py, faucet.py   (interfaces)
  adapters/       wallets/bitcoin_core.py, wallets/in_memory.py,
                  client_data/abc_http.py, persistence/sql_repository.py
  container.py    wiring (dependency injection)
abc_service/      mock ABC client-data service
bitcoind/         Bitcoin Core Docker image
scripts/          seed_regtest.py, demo.sh
tests/            39 unit/API tests
e2e/              Selenium UI tests (page object + 15 test runs)
docs/             requirements, architecture/SOLID, diagrams
```
