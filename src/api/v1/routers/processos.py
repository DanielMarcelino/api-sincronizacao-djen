from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Response,
    status
)

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from models.processo import ProcessoModel
from schemas.processo import ProcessoCreate, ProcessoResponse
from core.deps import get_db_session
from services.sincronizar_comunicacoes import sincronizar_comunicacoes

router = APIRouter()


@router.post(
    '/',
    description=(
        'Este endpoint cadastra o número de um novo processo para '
        'ser monitorado. \nApós a confirmação do cadastro, as '
        'publicações serão buscadas em segundo plano. '
        'Caso existam publicações para o processo cadadastrado, '
        'estarão disponiveis em alguns instantes.'
    ),
    summary=('Método de cadastro de um novo '
             'processo para ser monitorado.'),
    responses={
        status.HTTP_201_CREATED: {
            'description': 'Processo cadastrado com sucesso.',
            'model': ProcessoResponse
        },
        status.HTTP_200_OK: {
            'description': 'Processo já cadastrado.',
            'model': ProcessoResponse
        }
    },
    status_code=status.HTTP_201_CREATED,
    response_model=ProcessoResponse)
async def post_processo(processo_create: ProcessoCreate, response: Response,
                        background_tasks: BackgroundTasks,
                        db_session: AsyncSession = Depends(get_db_session)):
    async with db_session.begin():
        stmt = select(ProcessoModel).where(
            ProcessoModel.numero_processo_cnj
            == processo_create.numero_processo_cnj
        )
        result = await db_session.execute(stmt)
        processo_existente = result.scalar_one_or_none()

        if processo_existente:
            response.status_code = 200
            return processo_existente

        novo_processo = ProcessoModel(
            numero_processo_cnj=processo_create.numero_processo_cnj)
        db_session.add(novo_processo)
        await db_session.commit()

    # Adiciona uma tarefa executada em segundo plano que irá
    # sincronizar as comunicações publicadas para o processo cadastrado
    background_tasks.add_task(
        func=sincronizar_comunicacoes, processo_id=novo_processo.id)
    return novo_processo
