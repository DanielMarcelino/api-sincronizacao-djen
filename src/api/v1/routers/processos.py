from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Path,
    Response,
    status
)
from fastapi.responses import JSONResponse

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from models.processo import ProcessoModel
from schemas.processo import ProcessoCreate, ProcessoResponse
from schemas.paginate import PaginatedResponse, paginate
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


@router.post('/{processo_id}/sincronizar', description=(
    'Este endpoint dispara uma tarefa em segundo plano responsável por '
    'sincronizar novas publicações de um processo cadastrado.'),
    summary=('Método de iniciar uma sincronização '
             'de novas comunicações de um processo.'),
    responses={
        status.HTTP_202_ACCEPTED: {
            'description': ('O processo de sincronização de novas '
                            'comunicações foi iniciado com sucesso.'),
            'content': {
                'application/json': {
                    'example': {
                        'msg': 'Sua solicitação de sincronização foi '
                               'recebida e está na fila de processamento.'
                    }
                }
            }
        },
        status.HTTP_404_NOT_FOUND: {
            'description': 'Processo não encontrado.',
            'content': {
                'application/json': {
                    'example': {
                        'detail': 'Não existe processo com ID {processo_id}.'
                    }
                }
            }
        }
},
    status_code=status.HTTP_202_ACCEPTED)
async def post_sincronizar_processo(
    background_tasks: BackgroundTasks,
    processo_id: int = Path(description='ID do processo'),
    db_session: AsyncSession = Depends(get_db_session)
):
    stmt = select(ProcessoModel).where(
        ProcessoModel.id == processo_id)
    result = await db_session.execute(stmt)
    processo = result.scalar_one_or_none()

    if not processo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f'Não existe processo com ID {processo_id}.')

    # Adiciona uma tarefa executada em segundo plano que irá
    # sincronizar as comunicações publicadas para o processo cadastrado
    background_tasks.add_task(
        func=sincronizar_comunicacoes, processo_id=processo.id)

    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={
        'msg': ('Sua solicitação de sincronização foi recebida '
                'com sucesso e está na fila de processamento.')}
    )


@router.get(
    '/',
    description=('Este endpoint retorna a lista de '
                 'processos cadastrados e suas informações.'),
    summary='Método de consulta de lista de processos cadastrados.',
    status_code=status.HTTP_200_OK,
    response_model=PaginatedResponse[ProcessoResponse])
async def get_processos(page: int = Query(
                        default=1, description='Número da página atual', gt=0),
                        page_size: int = Query(
                            default=20,
                            description='Quantidade de itens por página',
                            gt=0, lt=101),
                        db_session: AsyncSession = Depends(get_db_session)):
    return await paginate(
        db_session=db_session, model=ProcessoModel,
        schema=ProcessoResponse, page=page, page_size=page_size)


@router.get(
    '/{processo_id}',
    description=('Este endpoint retorna as informações '
                 'individuais de um processo cadastrado.'),
    summary='Método de consulta individual de um processo cadastrado.',
    responses={
        status.HTTP_200_OK: {
            'description': 'Processo encontrado.',
            'model': ProcessoResponse
        },
        status.HTTP_404_NOT_FOUND: {
            'description': 'Processo não encontrado.',
            'content': {
                'application/json': {
                    'example': {
                        'detail': 'Não existe processo com ID {processo_id}.'
                    }
                }
            }
        }
    },
    status_code=status.HTTP_200_OK, response_model=ProcessoResponse)
async def get_processo(processo_id: int = Path(description='ID do processo'),
                       db_session: AsyncSession = Depends(get_db_session)):
    query = select(ProcessoModel).where(
        ProcessoModel.id == processo_id)
    result = await db_session.execute(query)
    processo = result.scalar_one_or_none()

    if not processo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f'Não existe processo com ID {processo_id}.')

    return processo


@router.delete(
    '/{processo_id}',
    description=('Este endpoint apaga um processo '
                 'cadastrado identificado pelo seu ID.'),
    summary='Método de exclusão de um processo cadastrado.',
    responses={
            status.HTTP_204_NO_CONTENT: {
                'description': 'Processo apagado.',
            },
        status.HTTP_404_NOT_FOUND: {
                'description': 'Processo não encontrado.',
                'content': {
                    'application/json': {
                        'example': {
                            'detail': ('Não existe processo '
                                       'com ID {processo_id}.')
                        }
                    }
                }
            }
    },
    status_code=status.HTTP_204_NO_CONTENT)
async def delete_processo(
    processo_id: int = Path(description='ID do processo'),
    db_session: AsyncSession = Depends(get_db_session)
):

    async with db_session.begin():
        query = select(ProcessoModel).where(ProcessoModel.id == processo_id)
        result = await db_session.execute(query)
        processo = result.scalar_one_or_none()

        if processo:
            await db_session.delete(processo)
            return Response(status_code=status.HTTP_204_NO_CONTENT)
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'Não existe processo com ID {processo_id}.')
