from openai import OpenAI

from app.config import get_settings


def get_openai_client() -> OpenAI:
    """Create a configured OpenAI client for proxyapi.ru."""
    settings = get_settings()
    return OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
    )
