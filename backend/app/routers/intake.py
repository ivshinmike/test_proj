from fastapi import APIRouter, File, HTTPException, UploadFile

from app.models import ClarificationSendRequest, EmailIntakeRequest, WebOrderRequest
from app.services.channel_messaging import send_clarification_to_channel
from app.services.order_intake import (
    get_audit_logs_page,
    get_manager_statistics,
    get_order_messages,
    get_orders_page,
    get_queue,
    intake_email_file,
    intake_email_order,
    intake_web_order,
    seed_demo_orders,
)


router = APIRouter(prefix="/api/v1", tags=["order-intake"])


@router.post("/intake/email")
def intake_email(payload: EmailIntakeRequest) -> dict[str, object]:
    """Accept a raw email and put it into the processing flow."""
    return intake_email_order(payload.raw_email)


@router.post("/intake/email-file")
async def intake_email_file_route(file: UploadFile = File(...)) -> dict[str, object]:
    """Accept an uploaded .eml file and put it into the processing flow."""
    raw_bytes = await file.read()
    try:
        return intake_email_file(file.filename or "uploaded.eml", raw_bytes)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/intake/web-form")
def intake_web_form(payload: WebOrderRequest) -> dict[str, object]:
    """Accept a web-form order and put it into the same queue."""
    return intake_web_order(payload)


@router.post("/demo-orders/seed")
def seed_demo_orders_route() -> dict[str, object]:
    """Create several valid demo web orders."""
    return seed_demo_orders()


@router.get("/orders")
def list_orders_route(
    search: str | None = None,
    status: str | None = None,
    source_channel: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, object]:
    """List accepted orders with filters and pagination."""
    return get_orders_page(
        search=search,
        status=status,
        source_channel=source_channel,
        page=page,
        page_size=page_size,
    )


@router.get("/queue")
def list_queue_route() -> dict[str, object]:
    """Show the unified processing queue."""
    return {"items": get_queue()}


@router.get("/orders/stats")
def order_statistics_route() -> dict[str, object]:
    """Return manager statistics and analytics for orders."""
    return get_manager_statistics()


@router.get("/audit-logs")
def list_audit_logs_route(
    order_id: str | None = None,
    actor_type: str | None = None,
    action: str | None = None,
    status: str | None = None,
    request_id: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, object]:
    """Return audit events with optional filters."""
    return get_audit_logs_page(
        order_id=order_id,
        actor_type=actor_type,
        action=action,
        status=status,
        request_id=request_id,
        page=page,
        page_size=page_size,
    )


@router.get("/orders/{order_id}/messages")
def list_order_messages_route(order_id: str) -> dict[str, object]:
    """Return the stored message history for one order."""
    return {"items": get_order_messages(order_id)}


@router.post("/orders/{order_id}/send-clarification")
def send_clarification_route(order_id: str, payload: ClarificationSendRequest) -> dict[str, object]:
    """Send a clarification message back to the original order channel."""
    try:
        return send_clarification_to_channel(order_id, payload)
    except ValueError as error:
        status_code = 404 if "not found" in str(error).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(error)) from error
