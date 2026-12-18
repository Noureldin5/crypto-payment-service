#!/bin/sh
# Entry point for the single-container image (Dockerfile.single).
# 1. start Bitcoin Core (regtest)  2. create + fund wallets  3. start a miner loop
# 4. start the API (which also serves the ABC mock under /abc)
set -e

PORT="${PORT:-8000}"                       # Render / Railway inject $PORT
export ABC_BASE_URL="${ABC_BASE_URL:-http://127.0.0.1:${PORT}/abc}"
mkdir -p /srv/data /root/.bitcoin

if [ "$WALLET_BACKEND" = "bitcoin" ]; then
  CLI="bitcoin-cli -regtest -rpcuser=${BTC_RPC_USER} -rpcpassword=${BTC_RPC_PASSWORD}"

  echo ">> starting bitcoind (regtest)"
  bitcoind -regtest -daemon -server \
    -rpcbind=127.0.0.1 -rpcallowip=127.0.0.1 \
    -rpcuser="${BTC_RPC_USER}" -rpcpassword="${BTC_RPC_PASSWORD}" \
    -fallbackfee=0.0001 -dbcache=16 -maxmempool=5 -par=1 -rpcthreads=4

  echo ">> waiting for bitcoind RPC"
  i=0
  until $CLI getblockcount >/dev/null 2>&1; do
    i=$((i+1)); [ "$i" -gt 60 ] && echo "bitcoind did not start" && exit 1
    sleep 1
  done

  echo ">> seeding wallets"
  python -m scripts.seed_regtest

  echo ">> starting miner (1 block / 10s)"
  ( while true; do $CLI -rpcwallet=miner -generate 1 >/dev/null 2>&1; sleep 10; done ) &
fi

echo ">> starting API on port ${PORT}"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
