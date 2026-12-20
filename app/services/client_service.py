"""Application layer: what the dashboard shows about clients and their wallets.

Combines the two sources the payment flow already uses: ABC (who the client
is, ACTIVE/BLOCKED) and the wallet (does a wallet exist, what is its balance).
Like PaymentService it only knows the ports, never Bitcoin or HTTP.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal

from app.domain.exceptions import ClientWalletNotFound, FaucetDisabled, WalletError
from app.ports.client_data import ClientDataProvider
from app.ports.faucet import TestFaucet
from app.ports.wallet import WalletProvider

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ClientOverview:
    client_id: str
    full_name: str
    email: str
    status: str
    wallet_id: str | None
    balance: Decimal | None  # None = no wallet, or the wallet could not be read


class ClientService:
    def __init__(self, wallet: WalletProvider, client_data: ClientDataProvider,
                 faucet: TestFaucet | None = None):
        self.wallet = wallet
        self.client_data = client_data
        self.faucet = faucet

    @property
    def faucet_enabled(self) -> bool:
        return self.faucet is not None

    def list_clients(self) -> list[ClientOverview]:
        clients = sorted(self.client_data.list_clients(), key=lambda c: c.client_id)
        return [self._overview(c) for c in clients]

    def top_up(self, client_id: str, amount: Decimal) -> ClientOverview:
        if self.faucet is None:
            raise FaucetDisabled()
        wallet_id = self.wallet.find_wallet(client_id)
        if wallet_id is None:
            raise ClientWalletNotFound(client_id)
        result = self.faucet.top_up(wallet_id, amount)
        log.info("topped up %s with %s (tx %s)", wallet_id, amount, result.tx_id)
        client = self.client_data.get_client(client_id)
        if client is None:  # wallet exists but ABC doesn't know the client
            return ClientOverview(client_id, "", "", "UNKNOWN", wallet_id,
                                  self.wallet.get_balance(wallet_id))
        return self._overview(client)

    def _overview(self, c) -> ClientOverview:
        wallet_id = balance = None
        try:
            wallet_id = self.wallet.find_wallet(c.client_id)
            if wallet_id is not None:
                balance = self.wallet.get_balance(wallet_id)
        except WalletError:
            log.warning("could not read wallet for client %s", c.client_id)
        return ClientOverview(c.client_id, c.full_name, c.email, c.status, wallet_id, balance)
