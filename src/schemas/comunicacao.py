from datetime import datetime, date
from typing import Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator
)

from core.configs import settings


class ComunicacaoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, validate_assignment=True)

    id: int
    fk_comunicacao_processo_id: int = Field(serialization_alias='processo_id')
    djen_id: int
    djen_hash: str
    sigla_tribunal: str
    tipo_comunicacao: str
    orgao_julgador: str
    meio_publicacao: str
    texto: str
    link_inteiro_teor: str | None = None
    data_disponibilizacao: date
    criado_em: datetime

    link_certidao: Optional[str | None] = None

    @model_validator(mode='after')
    def preencher_link_certidao(self):
        if self.link_certidao is None:
            self.link_certidao = (
                f'{settings.DJEN_API_URL}/{self.djen_hash}/certidao')
        return self

    @field_validator('criado_em', mode='after')
    @staticmethod
    def aplicar_timezone(value: datetime):
        if value is not None:
            return value.astimezone(settings.TIME_ZONE)
        return value
