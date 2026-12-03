from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy import func, select, event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from models.processo import ProcessoModel
from models.comunicacao import ComunicacaoModel
from schemas.processo import ProcessoCreate


@pytest.mark.asyncio
class BaseTest:
    """Base reutilizável de recursos para construir casos de teste.

    Cria o banco em memória e implementa halpers para
    cadastrar e consultar registros no banco.
    """

    @pytest_asyncio.fixture(autouse=True)
    async def setup(self):
        """Cria banco em memória."""
        self.engine = create_async_engine(
            'sqlite+aiosqlite:///:memory:',
            poolclass=StaticPool,
            connect_args={'check_same_thread': False},
        )

        # Esse trecho liga o suporte a chaves estrangeiras do SQLite
        # em toda conexão que o engine abrir.
        # Essa implementação força a exclusão em cascata de registros
        # relacionados por FKs.
        @event.listens_for(self.engine.sync_engine, 'connect')
        def _fk_on(dbapi_conn, _):
            cursor = dbapi_conn.cursor()
            cursor.execute('PRAGMA foreign_keys=ON')
            cursor.close()

        async with self.engine.begin() as conn:
            await conn.run_sync(ProcessoModel.metadata.create_all)
            await conn.run_sync(ComunicacaoModel.metadata.create_all)

        self.db_session_factory = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )

        yield

        await self.engine.dispose()

    # ------------------------------------------------------------ helpers
    async def _criar_processo(self, numero: str) -> ProcessoModel:
        async with self.db_session_factory() as session:
            numero = ProcessoCreate(
                numero_processo_cnj=numero).numero_processo_cnj
            processo = ProcessoModel(numero_processo_cnj=numero)
            session.add(processo)
            await session.commit()
            await session.refresh(processo)
            return processo

    async def _criar_varios_processos(self, quantidade: int) -> list[int]:
        """Cria `quantidade` processos e devolve seus ids."""
        ids = []
        for n in range(1, quantidade + 1):
            processo = await self._criar_processo(f'{n:07d}-23.2024.8.24.0001')
            ids.append(processo.id)
        return ids

    async def _contar_processos(self) -> int:
        async with self.db_session_factory() as session:
            result = await session.execute(
                select(func.count()).select_from(ProcessoModel)
            )
            return result.scalar_one()

    async def _obter_processo(self, processo_id: int) -> ProcessoModel:
        async with self.db_session_factory() as session:
            result = await session.execute(
                select(ProcessoModel).where(ProcessoModel.id == processo_id)
            )
            return result.scalar_one()

    async def _existe_processo(self, processo_id: int) -> bool:
        async with self.db_session_factory() as session:
            result = await session.execute(
                select(ProcessoModel).where(ProcessoModel.id == processo_id)
            )
            return result.scalar_one_or_none() is not None

    async def _listar_processos(self) -> list[ProcessoModel]:
        async with self.db_session_factory() as session:
            result = await session.execute(
                select(ProcessoModel).order_by(ProcessoModel.id)
            )
            return list(result.scalars().all())

    async def _criar_comunicacao(
        self, processo_id: int, djen_id: int,
        data: date = date(2026, 12, 1),
        link_inteiro_teor: str | None = None
    ) -> ComunicacaoModel:
        async with self.db_session_factory() as session:
            comunicacao = ComunicacaoModel(
                fk_comunicacao_processo_id=processo_id,
                djen_id=djen_id,
                djen_hash=f'hash-{djen_id}',
                sigla_tribunal='TJSC',
                tipo_comunicacao='Intimação',
                orgao_julgador='1ª Vara Cível',
                meio_publicacao='DJEN',
                texto=f'texto {djen_id}',
                link_inteiro_teor=link_inteiro_teor,
                data_disponibilizacao=data,
            )
            session.add(comunicacao)
            await session.commit()
            return comunicacao

    async def _criar_varias_comunicacoes(
        self, processo_id: int, quantidade: int, inicio: int = 1
    ) -> list[int]:
        """Cria comunicações com datas crescentes
        (djen_id maior = mais nova)."""
        ids = []
        for i in range(quantidade):
            djen_id = inicio + i
            await self._criar_comunicacao(
                processo_id, djen_id, date(2024, 1, 1 + i)
            )
            ids.append(djen_id)
        return ids

    async def _listar_comunicacoes(self) -> list[ComunicacaoModel]:
        async with self.db_session_factory() as session:
            result = await session.execute(
                select(ComunicacaoModel).order_by(ComunicacaoModel.djen_id)
            )
            return list(result.scalars().all())

    async def _contar_comunicacoes(self) -> int:
        async with self.db_session_factory() as session:
            result = await session.execute(
                select(func.count()).select_from(ComunicacaoModel)
            )
            return result.scalar_one()
