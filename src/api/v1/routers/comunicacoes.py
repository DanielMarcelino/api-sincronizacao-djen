from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Path,
    status
)

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from models.comunicacao import ComunicacaoModel
from schemas.comunicacao import ComunicacaoResponse
from schemas.paginate import PaginatedResponse, paginate
from core.deps import get_db_session

router = APIRouter()


@router.get(
    '/',
    description=(
        'Este endpoint retorna a lista de comunicações '
        'sincronizadas ordenadas pela data de disponibilização'
        ' em ordem decrescente.'),
    summary=('Método de listagem  das comunicações sincronizadas com suporte '
             'a filtro pelo ID do processo.'),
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


@router.get(
    '/{comunicacao_id}',
    description=('Este endpoint retorna os dados de '
                 'uma comunicação processual identificada pelo '
                 'seu ID interno.'),
    summary='Método de consulta de uma comunicação individual.',
    status_code=status.HTTP_200_OK,
    response_model=ComunicacaoResponse,
    responses={
        status.HTTP_200_OK: {
            'description': 'Comunicação encontrada.',
            'model': ComunicacaoResponse
        },
        status.HTTP_404_NOT_FOUND: {
            'description': 'Comunicação não encontrada.',
            'content': {
                'application/json': {
                    'example': {
                        'detail': ('Não existe comunicação '
                                   'com ID {comunicacao_id}.')
                    }
                }
            }
        }
    }
)
async def get_comunicacao(
    comunicacao_id: int = Path(description='ID interno de uma comunicação'),
    db_session: AsyncSession = Depends(get_db_session)
):
    query = select(ComunicacaoModel).where(
        ComunicacaoModel.id == comunicacao_id)
    result = await db_session.execute(query)
    comunicacao = result.scalar_one_or_none()

    if not comunicacao:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f'Não existe comunicação com ID {comunicacao_id}.')
    return comunicacao
