
from datetime import datetime
from re import sub
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.configs import settings


class ProcessoCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    numero_processo_cnj: str = Field(
        description=('Número do processo no padrão CNJ '
                     'NNNNNNN-DD.AAAA.J.TR.OOOO com ou sem máscara.')
    )

    @field_validator('numero_processo_cnj', mode='after')
    @staticmethod
    def validar_cnj(numero_processo_cnj: str):
        cnj_limpo = sub(r'\D', '', numero_processo_cnj)
        if len(cnj_limpo) != 20:
            raise ValueError(
                'O número do processo está fora do padrão CNJ.')
        return cnj_limpo


class ProcessoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    numero_processo_cnj: str
    criado_em: datetime
    ultima_atualizacao: Optional[datetime] = Field(
        default=None,
        description=('Data e Horário da última sincronização de '
                     'publicações realizada pela consulta à base do DJEN.')
    )

    @field_validator('numero_processo_cnj', mode='after')
    @staticmethod
    def aplicar_mascara_cnj(numero_processo_cnj: str):
        """
        Aplica a máscara CNJ ao número do processo.
        Ex.: NNNNNNN-DD.AAAA.J.TR.OOOO.
        """
        return sub(r'(\d{7})(\d{2})(\d{4})(\d{1})(\d{2})(\d{4})',
                   r'\g<1>-\g<2>.\g<3>.\g<4>.\g<5>.\g<6>', numero_processo_cnj)

    @field_validator('criado_em', 'ultima_atualizacao', mode='after')
    @staticmethod
    def aplicar_timezone(value: datetime):
        if value is not None:
            return value.astimezone(settings.TIME_ZONE)
        return value
