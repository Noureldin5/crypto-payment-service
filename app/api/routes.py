"""HTTP layer: only translates HTTP <-> service calls. No business logic here."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status

from app.api.schemas import (
    ClientResponse, ClientsResponse, CreatePaymentRequest, PaymentResponse, PaymentSummary,
    TopUpRequest,
)
from app.container import get_client_service, get_payment_service, get_settings
from app.domain.exceptions import (
    ClientServiceUnavailable, ClientWalletNotFound, FaucetDisabled, PaymentNotFound, WalletError,
)
from app.domain.models import PaymentStatus
from app.services.client_service import ClientService
from app.services.payment_service import PaymentService

router = APIRouter()


def authenticate_caller(x_api_key: str = Header(..., alias="X-API-Key")) -> str:
    """Which service is calling us? Returns its name, or 401."""
    caller = get_settings().callers.get(x_api_key)
    if caller is None:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return caller


@router.get("/health", tags=["system"])
def health():
    return {"status": "ok"}


@router.post("/payments", response_model=PaymentResponse, tags=["payments"],
             status_code=status.HTTP_201_CREATED)
def create_payment(
    body: CreatePaymentRequest,
    response: Response,
    caller: str = Depends(authenticate_caller),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    service: PaymentService = Depends(get_payment_service),
):
    payment = service.create_payment(
        client_id=body.client_id, amount=body.amount, currency=body.currency,
        caller_service=caller, description=body.description, idempotency_key=idempotency_key,
    )
    # 201 = paid or in progress, 402 = payment declined (business failure)
    if payment.status == PaymentStatus.FAILED:
        response.status_code = status.HTTP_402_PAYMENT_REQUIRED
    return PaymentResponse.from_domain(payment)


@router.get("/payments/summary", response_model=PaymentSummary, tags=["payments"])
def payments_summary(
    _: str = Depends(authenticate_caller),
    service: PaymentService = Depends(get_payment_service),
):
    """Counters over all payments (used by the dashboard)."""
    return service.summary()


@router.get("/payments/{payment_id}", response_model=PaymentResponse, tags=["payments"])
def get_payment(
    payment_id: str,
    _: str = Depends(authenticate_caller),
    service: PaymentService = Depends(get_payment_service),
):
    try:
        return PaymentResponse.from_domain(service.get_payment(payment_id))
    except PaymentNotFound:
        raise HTTPException(status_code=404, detail="Payment not found")


@router.get("/payments", response_model=list[PaymentResponse], tags=["payments"])
def list_payments(
    limit: int = 50,
    status: PaymentStatus | None = None,
    client_id: str | None = None,
    _: str = Depends(authenticate_caller),
    service: PaymentService = Depends(get_payment_service),
):
    """Newest first. Optional filters: `?status=FAILED`, `?client_id=2` (combinable)."""
    payments = service.list_payments(min(limit, 200), status=status, client_id=client_id)
    return [PaymentResponse.from_domain(p) for p in payments]



# ---------- clients and wallets (dashboard panel) ----------

@router.get("/clients", response_model=ClientsResponse, tags=["clients"])
def list_clients(
    _: str = Depends(authenticate_caller),
    service: ClientService = Depends(get_client_service),
):
    """Every ABC client with its status, whether it has a wallet, and the wallet balance."""
    try:
        clients = service.list_clients()
    except ClientServiceUnavailable:
        raise HTTPException(status_code=503, detail="Client data service unavailable")
    return ClientsResponse(faucet_enabled=service.faucet_enabled,
                           clients=[ClientResponse.from_overview(c) for c in clients])


@router.post("/clients/{client_id}/top-up", response_model=ClientResponse, tags=["clients"])
def top_up_client(
    client_id: str,
    body: TopUpRequest,
    _: str = Depends(authenticate_caller),
    service: ClientService = Depends(get_client_service),
):
    """Test networks only: add test BTC to a client's wallet so demos don't run dry."""
    try:
        return ClientResponse.from_overview(service.top_up(client_id, body.amount))
    except FaucetDisabled:
        raise HTTPException(status_code=403, detail="Top-ups are disabled on this network")
    except ClientWalletNotFound:
        raise HTTPException(status_code=404, detail="Client has no wallet")
    except WalletError as exc:
        raise HTTPException(status_code=502, detail=f"Wallet error: {exc}")
