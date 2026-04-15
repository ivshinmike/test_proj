from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.config import get_settings


router = APIRouter(tags=["web-form"])


@router.get("/", response_class=HTMLResponse)
def landing_page() -> str:
    """Serve the demo storefront landing page."""
    settings = get_settings()
    return open(settings.demo_shop_path, "r", encoding="utf-8").read()


@router.get("/demo-shop", response_class=HTMLResponse)
def demo_shop_page() -> str:
    """Serve the demo storefront page."""
    settings = get_settings()
    return open(settings.demo_shop_path, "r", encoding="utf-8").read()


@router.get("/order-form", response_class=HTMLResponse)
def order_form_page() -> str:
    """Serve the simple HTML form for manual order intake."""
    settings = get_settings()
    return open(settings.web_form_path, "r", encoding="utf-8").read()


@router.get("/operator", response_class=HTMLResponse)
def operator_page() -> str:
    """Serve the operator dashboard page."""
    settings = get_settings()
    return open(settings.operator_dashboard_path, "r", encoding="utf-8").read()


@router.get("/operator/audit", response_class=HTMLResponse)
def operator_audit_page() -> str:
    """Serve the dedicated audit page."""
    settings = get_settings()
    return open(settings.audit_dashboard_path, "r", encoding="utf-8").read()


@router.get("/manager", response_class=HTMLResponse)
def manager_page() -> str:
    """Serve the manager dashboard page."""
    settings = get_settings()
    return open(settings.manager_dashboard_path, "r", encoding="utf-8").read()
