import logging
from os import getenv
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Configurações gerais usadas na aplicação.
    """
    API_PREFIX: str = '/api'
    DB_URL: str = getenv(
        'getenv',
        ('postgresql+asyncpg://'
         'postgres:k4aVuM95FNaJ@djen-sync-db:5432/djen_sync')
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
