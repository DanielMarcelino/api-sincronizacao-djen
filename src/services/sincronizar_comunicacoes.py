from datetime import datetime
from math import ceil
from typing import Dict, List, Any
import logging

import requests
from requests.exceptions import HTTPError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.exc import NoResultFound
from tenacity import (
    before_sleep_log,
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)

from core.configs import settings
from core.database import Session as DbSession
from models.processo import ProcessoModel
from models.comunicacao import ComunicacaoModel


class SincronizadorComunicacoes:
    HEADERS = {
        'Host': 'comunicaapi.pje.jus.br',
        'User-Agent': (
            'Mozilla/5.0 (X11; Linux x86_64; rv:161.0) '
            'Gecko/20100101 Firefox/161.0'
        ),
        'Accept': 'application/json',
        'Accept-Language': 'pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7',
        'Accept-Encoding': 'gzip, deflate, br, zstd',
        'Origin': 'https://comunicaapi.pje.jus.br',
        'Referer': 'https://comunicaapi.pje.jus.br/',
        'Connection': 'keep-alive',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
        'Priority': 'u=0',
        'Pragma': 'no-cache',
        'Cache-Control': 'no-cache',
        'TE': 'trailers',
    }
    ITENS_POR_PAGINA = 99

    def __init__(self, processo_id: int) -> None:
        self.processo_id = processo_id
        self.ids_comunicacoes_armazenadas: set[int]
        self.processo: ProcessoModel

    async def sincronizar_comunicacoes(self) -> None:
        logging.info(
            'Iniciando sincronização de novas comunicações do processo ID %d',
            self.processo_id)

        async with DbSession() as db_session:
            await self._carregar_processo(db_session=db_session)

            novas_comunicacoes = await self._buscar_novas_comunicacoes()

            db_session.add_all([
                ComunicacaoModel(
                    fk_comunicacao_processo_id=self.processo.id,
                    djen_id=dados['id'],
                    djen_hash=dados['hash'].strip(),
                    sigla_tribunal=dados['siglaTribunal'].strip(),
                    tipo_comunicacao=dados['tipoComunicacao'].strip(),
                    orgao_julgador=dados['nomeOrgao'].strip(),
                    meio_publicacao=dados['meiocompleto'].strip(),
                    texto=dados['texto'],
                    link_inteiro_teor=dados['link'] and dados['link'].strip(),
                    data_disponibilizacao=datetime.strptime(
                        dados['datadisponibilizacao'].strip(),
                        '%d/%m/%Y'
                    ).date()
                )
                for dados in novas_comunicacoes
            ])
            
            self.processo.ultima_atualizacao = datetime.now(settings.TIME_ZONE)
            await db_session.commit()

        logging.info(
            ('%d novas publicações foram '
             'sincronizadas para o processo ID %d'),
            len(novas_comunicacoes), self.processo_id)

    async def _carregar_processo(self, db_session: AsyncSession):
        logging.info('Carregando dados processo ID %d', self.processo_id)
        # Carrega dados do processo
        query_processo = select(
            ProcessoModel
        ).where(
            ProcessoModel.id == self.processo_id
        )
        result_processo = await db_session.execute(query_processo)
        try:
            self.processo = result_processo.scalar_one()
        except NoResultFound:
            logging.error(
                'Não existe registro de processo com o ID %d',
                self.processo_id)
            raise

        # Carrega os ids das publicações do processo que ja estão
        # armazenadas no banco
        query_ids_comunicacoes = select(ComunicacaoModel.djen_id).where(
            ComunicacaoModel.fk_comunicacao_processo_id == self.processo_id)
        result_ids_comunicacoes = await db_session.execute(
            query_ids_comunicacoes)
        self.ids_comunicacoes_armazenadas = set(
            result_ids_comunicacoes.scalars().all())

        logging.info(
            ('Processo ID %d encontrado Número: %s '
             'Comunicações armazenadas: %d Última atualização: %s'),
            self.processo_id, self.processo.numero_processo_cnj,
            len(self.ids_comunicacoes_armazenadas),
            (
                self.processo.ultima_atualizacao
                and self.processo.ultima_atualizacao.astimezone(
                    settings.TIME_ZONE)
            )
        )

    async def _buscar_novas_comunicacoes(self) -> List[Dict[str, Any]]:
        resultado = await self._buscar_comunicacoes_no_djen(pagina=1)

        logging.info(
            '%d publicações encontradas para o processo ID %d',
            resultado['count'], self.processo_id)

        paginas = ceil(resultado['count'] / self.ITENS_POR_PAGINA)
        novas_comunicacoes: List[Dict[str, Any]] = []

        # Processa o resultado da primeira página
        for comunicacao in resultado['items']:
            if comunicacao['id'] not in self.ids_comunicacoes_armazenadas:
                novas_comunicacoes.append(comunicacao)

        # Processa o resultado das proximas páginas se existirem
        for pagina in range(2, paginas + 1):
            resultado = await self._buscar_comunicacoes_no_djen(pagina=pagina)
            for comunicacao in resultado['items']:
                if comunicacao['id'] not in self.ids_comunicacoes_armazenadas:
                    novas_comunicacoes.append(comunicacao)

        return novas_comunicacoes

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=2, max=10,),
        retry=retry_if_exception_type(HTTPError),
        before_sleep=before_sleep_log(logging, logging.WARNING),
    )
    async def _buscar_comunicacoes_no_djen(self,
                                           pagina: int) -> Dict[str, Any]:
        logging.info(
            ('Buscando novas publicações de comunicações '
             'no DJEN do processo ID %d Pagina: %d'),
            self.processo_id, pagina)
        parametros_busca = self._obter_parametros(
            self.processo.numero_processo_cnj, pagina)
        response = requests.get(url=settings.DJEN_API_URL,
                                headers=self.HEADERS, params=parametros_busca)
        response.raise_for_status()
        return response.json()

    def _obter_parametros(self, numero_processo: str,
                          pagina: int = 1) -> Dict[str, str | int]:
        return {
            'numeroProcesso': numero_processo,
            'dataDisponibilizacaoInicio': datetime.min.strftime('%Y-%m-%d'),
            'dataDisponibilizacaoFim': datetime.now().strftime('%Y-%m-%d'),
            'pagina': pagina,
            'itensPorPagina': self.ITENS_POR_PAGINA
        }


async def sincronizar_comunicacoes(processo_id: int) -> None:
    buscado = SincronizadorComunicacoes(processo_id=processo_id)
    await buscado.sincronizar_comunicacoes()
