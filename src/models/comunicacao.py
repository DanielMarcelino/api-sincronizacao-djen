from datetime import datetime

from sqlalchemy import (
    String,
    DateTime,
    ForeignKey,
    Text,
    func
)
from sqlalchemy.orm import Mapped, mapped_column

from .base_model import DBBaseModel


class ComunicacaoModel(DBBaseModel):
    __tablename__ = 'comunicacoes'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    fk_comunicacao_processo_id: Mapped[int] = mapped_column(
        ForeignKey('processos.id', ondelete="CASCADE"),
        index=False, nullable=False)
    djen_id: Mapped[int] = mapped_column(nullable=False, unique=True)
    djen_hash: Mapped[str] = mapped_column(String(), nullable=False)
    sigla_tribunal: Mapped[str] = mapped_column(String(), nullable=False)
    tipo_comunicacao: Mapped[str] = mapped_column(String(), nullable=False)
    orgao_julgador: Mapped[str] = mapped_column(String(), nullable=False)
    meio_publicacao: Mapped[str] = mapped_column(String(), nullable=False)
    texto: Mapped[str] = mapped_column(Text(), nullable=False)
    link_inteiro_teor: Mapped[str | None] = mapped_column(String(),
                                                          nullable=True)
    data_disponibilizacao: Mapped[datetime] = mapped_column(
        DateTime(), index=True, nullable=False
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
