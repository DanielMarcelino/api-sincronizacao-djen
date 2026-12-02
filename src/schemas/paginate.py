from math import ceil
from typing import Sequence, TypeVar, Generic

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement


ModelT = TypeVar('ModelT')
SchemaT = TypeVar('SchemaT')


class PaginatedResponse(BaseModel, Generic[SchemaT]):
    total: int
    page: int
    page_size: int
    total_pages: int

    items: list[SchemaT]


async def paginate(
    db_session: AsyncSession,
    model: type[ModelT],
    schema: type[SchemaT],
    page: int = 1,
    page_size: int = 20,
    filters: Sequence[ColumnElement[bool]] = (),
    order_by: Sequence[ColumnElement] = ()
) -> PaginatedResponse[SchemaT]:
    """
    Retorna uma lista paginada de registros do banco de dados.

    Args:
        session: Sessão assíncrona do SQLAlchemy utilizada para executar
            as consultas.
        model: Modelo SQLAlchemy correspondente à tabela consultada.
        schema: Schema Pydantic utilizado para serializar os registros.
        page: Número da página atual, iniciando em 1.
        page_size: Quantidade máxima de registros por página.
        order_by: Lista opcional de atributos para ordenação.
        filters: Lista opcional de expressões de filtro SQLAlchemy,
            aplicadas tanto à consulta dos registros quanto à contagem total.

    Returns:
        PaginatedResponse contendo os registros serializados e os
        metadados da paginação, incluindo total de registros,
        página atual, tamanho da página e total de páginas.

    Raises:
        ValueError: Caso o número da página seja menor que 1 ou o
            tamanho da página esteja fora do intervalo permitido (1 a 100).
    """

    if page < 1:
        raise ValueError("page deve ser maior ou igual a 1")

    if not 1 <= page_size <= 100:
        raise ValueError("page_size deve estar entre 1 e 100")

    # Consulta a quantidade total de registros
    count_query = (
        select(func.count())
        .select_from(model)
        .where(*filters)
    )

    total = await db_session.scalar(count_query) or 0

    # Consulta os registros
    offset = (page - 1) * page_size

    query = (
        select(model)
        .where(*filters)
        .order_by(*order_by, model.id)  # type: ignore[attr-defined]
        .offset(offset)
        .limit(page_size)
    )

    result = await db_session.scalars(query)

    # Converte os objetos ORM em schemas Pydantic
    items = [
        schema.model_validate(item)  # type: ignore[attr-defined]
        for item in result.all()
    ]

    total_pages = ceil(total / page_size) if total else 0

    return PaginatedResponse[SchemaT](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
