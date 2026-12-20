"""Port (interface) for storing payments."""
from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain.models import Payment, PaymentStatus


class PaymentRepository(ABC):
    @abstractmethod
    def save(self, payment: Payment) -> None: ...

    @abstractmethod
    def get(self, payment_id: str) -> Payment | None: ...

    @abstractmethod
    def get_by_idempotency_key(self, caller_service: str, key: str) -> Payment | None: ...

    @abstractmethod
    def list_recent(self, limit: int = 50, status: PaymentStatus | None = None,
                    client_id: str | None = None) -> list[Payment]:
        """Newest first. Optional filters: exact status and/or exact client id."""

    @abstractmethod
    def summary(self) -> dict:
        """Totals over ALL payments: total, success, failed, collected."""
