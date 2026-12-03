from fastapi import FastAPI, APIRouter

from api.v1.routers import processos, comunicacoes
from core.configs import settings


VERSION_PREFIX = '/v1'

api_router = APIRouter()

api_router.include_router(
    processos.router,
    prefix=f'{VERSION_PREFIX}/processos',
    tags=["Processos"])

api_router.include_router(
    comunicacoes.router,
    prefix=f'{VERSION_PREFIX}/comunicacoes',
    tags=["Comunicações"])

app = FastAPI(
    title='Monitor de Processos e Comunicações do DJEN',
    version='1.0.0',
    description=(
        'API REST para cadastrar números de processos judiciais '
        '(padrão CNJ) e sincronizar, em segundo plano, as comunicações '
        'publicadas no DJEN (Diário de Justiça Eletrônico Nacional).'
    )
)

app.include_router(api_router, prefix=settings.API_PREFIX)
