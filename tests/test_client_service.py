"""ClientService: the wallets panel data and the test faucet."""
from decimal import Decimal

import pytest

from app.domain.exceptions import ClientWalletNotFound, FaucetDisabled, WalletError
from app.ports.client_data import ClientData
from app.services.client_service import ClientService


def test_lists_every_client_with_balance(client_service):
    by_id = {c.client_id: c for c in client_service.list_clients()}
    assert by_id["1"].balance == Decimal("5") and by_id["1"].wallet_id == "client_1"
    assert by_id["3"].status == "BLOCKED"


def test_client_without_wallet(client_service, clients):
    clients.clients["4"] = ClientData("4", "No Wallet", "d@x.com", "ACTIVE")
    c = next(c for c in client_service.list_clients() if c.client_id == "4")
    assert c.wallet_id is None and c.balance is None


def test_top_up_adds_funds(client_service):
    c = client_service.top_up("2", Decimal("1.5"))
    assert c.balance == Decimal("1.6")


def test_top_up_needs_a_wallet(client_service):
    with pytest.raises(ClientWalletNotFound):
        client_service.top_up("4", Decimal("1"))


def test_top_up_disabled_without_faucet(wallet, clients):
    service = ClientService(wallet, clients, faucet=None)
    assert service.faucet_enabled is False
    with pytest.raises(FaucetDisabled):
        service.top_up("1", Decimal("1"))


def test_wallet_down_still_lists_clients(client_service, wallet, monkeypatch):
    def boom(_):
        raise WalletError("bitcoind unreachable")
    monkeypatch.setattr(wallet, "get_balance", boom)
    clients = client_service.list_clients()
    assert len(clients) == 3 and all(c.balance is None for c in clients)
