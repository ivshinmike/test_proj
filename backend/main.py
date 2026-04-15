import logging

from app.config import get_settings
from app.logging_config import setup_logging
import uvicorn


if __name__ == "__main__":
    setup_logging()
    settings = get_settings()
    logging.getLogger(__name__).info(
        "Starting backend on %s:%s with database %s",
        settings.app_host,
        settings.app_port,
        settings.database_path,
    )
    uvicorn.run(
        "app.api:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=True,
    )
