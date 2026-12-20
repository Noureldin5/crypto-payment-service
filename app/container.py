"""Composition root: the ONLY place that knows which concrete classes are used.

Everything else depends on interfaces. Swapping Bitcoin for another wallet
means changing this file only.
"""
from __future__ import annotations

from decimal import Decimal
from functools import lru_cache

from app.adapters.client_data.abc_http import AbcHttpClientDataProvider
from app.adapters.persistence.sql_repository import SqlPaymentRepository
from app.adapters.wallets.bitcoin_core import BitcoinCoreWallet, BitcoinRpcClient
from app.adapters.wallets.in_memory import InMemoryWallet
from app.config import Settings
from app.ports.wallet import WalletProvider
from app.ports.client_data import ClientDataProvider
from app.ports.faucet import TestFaucet
from app.services.client_service import ClientService
from app.services.payment_service import PaymentService


@lru_cache
def get_settings() -> Settings:
    return Settings()


def build_wallet(settings: Settings) -> WalletProvider:
    if settings.wallet_backend == "memory":
        return InMemoryWallet({"1": Decimal("5"), "2": Decimal("0.1"), "3": Decimal("10")})
    rpc = BitcoinRpcClient(settings.btc_rpc_url, settings.btc_rpc_user, settings.btc_rpc_password)
    return BitcoinCoreWallet(rpc, merchant_wallet=settings.merchant_wallet,
                             faucet_wallet=settings.faucet_wallet)


# One wallet and one ABC client shared by both services.
@lru_cache
def get_wallet() -> WalletProvider:
    return build_wallet(get_settings())


@lru_cache
def get_client_data() -> ClientDataProvider:
    s = get_settings()
    return AbcHttpClientDataProvider(s.abc_base_url, s.abc_api_key)


@lru_cache
def get_client_service() -> ClientService:
    wallet = get_wallet()
    faucet = wallet if get_settings().faucet_enabled and isinstance(wallet, TestFaucet) else None
    return ClientService(wallet=wallet, client_data=get_client_data(), faucet=faucet)


@lru_cache
def get_payment_service() -> PaymentService:
    s = get_settings()
    return PaymentService(
        wallet=get_wallet(),
        client_data=get_client_data(),
        repository=SqlPaymentRepository(s.database_url),
        required_confirmations=s.required_confirmations,
    )
