import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class Settings:
    app_host: str
    app_port: int
    database_path: str
    openai_api_key: str
    openai_base_url: str
    openai_chat_model: str
    demo_shop_path: str
    web_form_path: str
    operator_dashboard_path: str
    audit_dashboard_path: str
    manager_dashboard_path: str
    worker_poll_interval: float
    crm_provider: str


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Read project settings from environment variables."""
    project_root = Path(__file__).resolve().parents[2]
    app_host = os.getenv("APP_HOST", "127.0.0.1").strip() or "127.0.0.1"
    app_port = int(os.getenv("APP_PORT", "8000").strip() or "8000")
    database_path = os.getenv("DATABASE_PATH", "backend/orders.db").strip() or "backend/orders.db"
    openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
    openai_base_url = os.getenv("OPENAI_BASE_URL", "https://api.proxyapi.ru/openai/v1").strip()
    openai_chat_model = os.getenv("OPENAI_CHAT_MODEL", "gpt-4.1-mini").strip() or "gpt-4.1-mini"
    worker_poll_interval = float(os.getenv("WORKER_POLL_INTERVAL", "2").strip() or "2")
    crm_provider = os.getenv("CRM_PROVIDER", "none").strip().lower() or "none"

    if not openai_api_key:
        raise ValueError("OPENAI_API_KEY is required")

    return Settings(
        app_host=app_host,
        app_port=app_port,
        database_path=str(project_root / database_path),
        openai_api_key=openai_api_key,
        openai_base_url=openai_base_url,
        openai_chat_model=openai_chat_model,
        demo_shop_path=str(project_root / "frontend" / "demo_shop.html"),
        web_form_path=str(project_root / "frontend" / "order_form.html"),
        operator_dashboard_path=str(project_root / "frontend" / "operator_dashboard.html"),
        audit_dashboard_path=str(project_root / "frontend" / "audit_dashboard.html"),
        manager_dashboard_path=str(project_root / "frontend" / "manager_dashboard.html"),
        worker_poll_interval=worker_poll_interval,
        crm_provider=crm_provider,
    )
