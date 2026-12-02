from fastapi import (
    APIRouter,
    Depends,
    Query,
    status
)

from sqlalchemy.ext.asyncio import AsyncSession

from models.comunicacao import ComunicacaoModel
from schemas.comunicacao import ComunicacaoResponse
from schemas.paginate import PaginatedResponse, paginate
from core.deps import get_db_session

router = APIRouter()


@router.get(
    '/',
    description=(
        'Este endpoint retorna a lista de comunicações '
        'sincronizadas ordenadas pela data de disponibilização no '
        'DJEN. Mais recentes primeiro.'),
    summary='Método de consulta e busca das comunicações sincronizadas.',
    status_code=status.HTTP_200_OK,
    response_model=PaginatedResponse[ComunicacaoResponse])
async def get_comunicacoes(
    processo_id: int = Query(default=None, description='ID de um processo'),
    page: int = Query(
        default=1, description='Número da página atual',
        gt=0),
    page_size: int = Query(
        default=20,
        description='Quantidade de itens por página',
        gt=0, lt=101),
    db_session: AsyncSession = Depends(get_db_session)
):
    order_by = (
        ComunicacaoModel.data_disponibilizacao.desc(),
    )
    filters = []
    if processo_id is not None:
        filters.append(
            ComunicacaoModel.fk_comunicacao_processo_id == processo_id)
    return await paginate(db_session=db_session,
                          model=ComunicacaoModel,
                          schema=ComunicacaoResponse,
                          page=page, page_size=page_size,
                          filters=filters,
                          order_by=order_by)
