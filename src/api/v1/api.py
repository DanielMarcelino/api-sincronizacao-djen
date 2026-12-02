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
    title=(
        'API De Monitoração de Comunicaççoes Processuais publicadas no '
        'Diário de Justiça Eletrônico Nacional e Plataforma de Editais (DJEN)'
    ),
    version='1.0.0',
    description=(
        'Uma serviço de API para cadastrar processos '
        'e monitorar publicações de comunicações processuais.'
    )
)

app.include_router(api_router, prefix=settings.API_PREFIX)
