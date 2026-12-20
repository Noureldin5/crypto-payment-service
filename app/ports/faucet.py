"""Port (interface) for funding a client wallet with TEST coins.

Kept separate from WalletProvider (Interface Segregation): taking payments
never needs it, and a wallet on a real network simply does not implement it.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal

from app.ports.wallet import TransferResult


class TestFaucet(ABC):
    __test__ = False  # not a pytest test class

    @abstractmethod
    def top_up(self, wallet_id: str, amount: Decimal) -> TransferResult:
        """Send `amount` test coins into the wallet and make them spendable."""
