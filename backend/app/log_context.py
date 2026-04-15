from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token


request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
order_id_var: ContextVar[str] = ContextVar("order_id", default="-")


def set_request_id(request_id: str) -> Token[str]:
    """Bind request_id to the current execution context."""
    return request_id_var.set(request_id)


def reset_request_id(token: Token[str]) -> None:
    """Restore the previous request_id value."""
    request_id_var.reset(token)


def get_request_id() -> str:
    """Read the current request_id from context."""
    return request_id_var.get()


@contextmanager
def bind_order_id(order_id: str):
    """Temporarily bind order_id to the current execution context."""
    token = order_id_var.set(order_id)
    try:
        yield
    finally:
        order_id_var.reset(token)


def get_order_id() -> str:
    """Read the current order_id from context."""
    return order_id_var.get()
