import logging
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Configurações gerais usadas na aplicação.
    """
    API_PREFIX: str = '/api'
    DB_URL: str = (
        'postgresql+asyncpg://root:k4aVuM95FNaJ@localhost:5432'
        '/api_comunicacoes'
    )
    TIME_ZONE: ZoneInfo = ZoneInfo("America/Sao_Paulo")
    DJEN_API_URL: str = 'https://comunicaapi.pje.jus.br/api/v1/comunicacao'

    model_config = SettingsConfigDict(
        case_sensitive=True
    )


settings = Settings()


logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s][%(module)s][%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
