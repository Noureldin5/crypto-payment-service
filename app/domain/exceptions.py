"""Domain and integration exceptions."""


class InvalidStateTransition(Exception):
    def __init__(self, current, new):
        super().__init__(f"Cannot move payment from {current} to {new}")
        self.current = current
        self.new = new


class WalletError(Exception):
    """Generic problem talking to the wallet (network down, RPC error...)."""


class InsufficientFundsError(WalletError):
    """Wallet rejected the transfer because the balance is too low."""


class ClientServiceUnavailable(Exception):
    """The ABC client-data service could not be reached."""


class PaymentNotFound(Exception):
    pass


class ClientWalletNotFound(Exception):
    """The client has no wallet, so there is nothing to top up."""


class FaucetDisabled(Exception):
    """Top-ups are switched off (FAUCET_ENABLED=false or the wallet has no faucet)."""
