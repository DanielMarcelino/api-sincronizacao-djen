from datetime import datetime

from sqlalchemy import String, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from .base_model import DBBaseModel


class ProcessoModel(DBBaseModel):
    __tablename__ = 'processos'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    numero_processo_cnj: Mapped[str] = mapped_column(
        String(20), unique=True, index=True, nullable=False
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    ultima_atualizacao: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
