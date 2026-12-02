# tests/services/test_buscador_djen.py
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from freezegun import freeze_time
import pytest
import pytest_asyncio
from requests.exceptions import HTTPError
from sqlalchemy.exc import NoResultFound
from tenacity import RetryError

from services.sincronizar_comunicacoes import (
    SincronizadorComunicacoes,
    sincronizar_comunicacoes,
)

from tests.base_test import BaseTest


NUMERO_CNJ = '0000001-23.2024.8.24.0001'
MODULO = ('services.sincronizar_comunicacoes')
ITENS_POR_PAGINA = SincronizadorComunicacoes.ITENS_POR_PAGINA


def _dados_comunicacao(djen_id: int, **sobrescrever) -> dict:
    """Monta um item no formato retornado pela API do DJEN."""
    dados = {
        'id': djen_id,
        'hash': f'hash-{djen_id}',
        'siglaTribunal': 'TJSC',
        'tipoComunicacao': 'Intimação',
        'nomeOrgao': '1ª Vara Cível',
        'meiocompleto': 'Diário de Justiça Eletrônico Nacional',
        'texto': f'Texto da comunicação {djen_id}',
        'link': f'https://exemplo.com/{djen_id}',
        'datadisponibilizacao': '15/03/2024',
    }
    dados.update(sobrescrever)
    return dados


def _resposta_djen(items: list[dict], count: int | None = None) -> MagicMock:
    """Simula o objeto Response retornado por requests.get."""
    response = MagicMock()
    response.json.return_value = {
        'count': len(items) if count is None else count,
        'items': items,
    }
    response.raise_for_status.return_value = None
    return response


class TestSincronizadorComunicacoes(BaseTest):
    """Testes do service que sincroniza comunicações do DJEN."""

    @pytest_asyncio.fixture(autouse=True)
    async def setup_service(self, setup):
        """Aponta o service para o banco em memória e mocka a rede.

        Depende do fixture `setup` da BaseTest, que cria o banco.
        """
        self.requests_get = MagicMock()

        # Evita esperar o backoff exponencial do tenacity nos testes de retry
        sleep_mock = AsyncMock()
        retry_obj = (
            SincronizadorComunicacoes._buscar_comunicacoes_no_djen.retry)

        with (
            patch(f'{MODULO}.DbSession', self.db_session_factory),
            patch(f'{MODULO}.requests.get', self.requests_get),
            patch.object(retry_obj, 'sleep', sleep_mock),
        ):
            yield

    # ------------------------------------------------- sincronização básica
    async def test_armazena_novas_comunicacoes(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        self.requests_get.return_value = _resposta_djen(
            [_dados_comunicacao(1), _dados_comunicacao(2)]
        )

        await sincronizar_comunicacoes(processo.id)

        comunicacoes = await self._listar_comunicacoes()
        assert [c.djen_id for c in comunicacoes] == [1, 2]
        assert all(
            c.fk_comunicacao_processo_id == processo.id for c in comunicacoes
        )

    @freeze_time('2026-12-02 00:30:00')
    async def test_converte_e_normaliza_campos(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        item = _dados_comunicacao(
            10,
            hash='  abc123  ',
            siglaTribunal=' TJSC ',
            tipoComunicacao=' Intimação ',
            nomeOrgao=' 2ª Vara ',
            meiocompleto=' DJEN ',
            link=' https://exemplo.com/10 ',
            datadisponibilizacao=' 05/01/2024 ',
        )
        self.requests_get.return_value = _resposta_djen([item])

        await sincronizar_comunicacoes(processo.id)

        (comunicacao,) = await self._listar_comunicacoes()
        assert comunicacao.djen_hash == 'abc123'
        assert comunicacao.sigla_tribunal == 'TJSC'
        assert comunicacao.tipo_comunicacao == 'Intimação'
        assert comunicacao.orgao_julgador == '2ª Vara'
        assert comunicacao.meio_publicacao == 'DJEN'
        assert comunicacao.link_inteiro_teor == 'https://exemplo.com/10'
        assert (comunicacao.data_disponibilizacao.isoformat()
                == '2024-01-05T00:00:00')

    async def test_link_nulo_e_armazenado_como_nulo(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        self.requests_get.return_value = _resposta_djen(
            [_dados_comunicacao(1, link=None)]
        )

        await sincronizar_comunicacoes(processo.id)

        (comunicacao,) = await self._listar_comunicacoes()
        assert comunicacao.link_inteiro_teor is None

    @freeze_time('2026-12-02 00:30:00-03:00')
    async def test_atualiza_ultima_atualizacao_do_processo(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        assert processo.ultima_atualizacao is None
        self.requests_get.return_value = _resposta_djen(
            [_dados_comunicacao(1)]
        )

        await sincronizar_comunicacoes(processo.id)

        atualizado = await self._obter_processo(processo.id)
        assert (atualizado.ultima_atualizacao
                == datetime.fromisoformat('2026-12-02T00:30:00'))

    @freeze_time('2026-12-02 01:00:00-03:00')
    async def test_sem_publicacoes_no_djen_nao_grava_nada(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        self.requests_get.return_value = _resposta_djen([], count=0)

        await sincronizar_comunicacoes(processo.id)

        assert await self._listar_comunicacoes() == []
        assert self.requests_get.call_count == 1
        # mesmo sem novidades, a sincronização é registrada
        atualizado = await self._obter_processo(processo.id)
        assert (atualizado.ultima_atualizacao
                == datetime.fromisoformat('2026-12-02 01:00:00'))

    # ------------------------------------------------------ deduplicação
    async def test_ignora_comunicacoes_ja_armazenadas(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        await self._criar_comunicacao(processo.id, djen_id=1)
        self.requests_get.return_value = _resposta_djen(
            [_dados_comunicacao(1), _dados_comunicacao(2)]
        )

        await sincronizar_comunicacoes(processo.id)

        comunicacoes = await self._listar_comunicacoes()
        assert [c.djen_id for c in comunicacoes] == [1, 2]

    async def test_executar_duas_vezes_nao_duplica(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        self.requests_get.return_value = _resposta_djen(
            [_dados_comunicacao(1), _dados_comunicacao(2)]
        )

        await sincronizar_comunicacoes(processo.id)
        await sincronizar_comunicacoes(processo.id)

        assert len(await self._listar_comunicacoes()) == 2

    async def test_nao_considera_comunicacoes_de_outro_processo(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        outro = await self._criar_processo('0000002-45.2024.8.24.0001')
        await self._criar_comunicacao(outro.id, djen_id=1)
        self.requests_get.return_value = _resposta_djen(
            [_dados_comunicacao(2)]
        )

        await sincronizar_comunicacoes(processo.id)

        comunicacoes = await self._listar_comunicacoes()
        por_processo = {c.djen_id: c.fk_comunicacao_processo_id
                        for c in comunicacoes}
        assert por_processo == {1: outro.id, 2: processo.id}

    # ------------------------------------------------------- paginação
    async def test_busca_todas_as_paginas(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        total = ITENS_POR_PAGINA + 1  # força 2 páginas
        pagina_1 = [_dados_comunicacao(i)
                    for i in range(1, ITENS_POR_PAGINA + 1)]
        pagina_2 = [_dados_comunicacao(total)]
        self.requests_get.side_effect = [
            _resposta_djen(pagina_1, count=total),
            _resposta_djen(pagina_2, count=total),
        ]

        await sincronizar_comunicacoes(processo.id)

        assert self.requests_get.call_count == 2
        paginas = [
            c.kwargs['params']['pagina']
            for c in self.requests_get.call_args_list
        ]
        assert paginas == [1, 2]
        assert len(await self._listar_comunicacoes()) == total

    async def test_uma_unica_pagina_faz_uma_unica_requisicao(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        self.requests_get.return_value = _resposta_djen(
            [_dados_comunicacao(1)], count=1
        )

        await sincronizar_comunicacoes(processo.id)

        assert self.requests_get.call_count == 1

    async def test_requisicao_usa_numero_do_processo_e_headers(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        self.requests_get.return_value = _resposta_djen([], count=0)

        await sincronizar_comunicacoes(processo.id)

        kwargs = self.requests_get.call_args.kwargs
        assert kwargs['params']['numeroProcesso'] == NUMERO_CNJ.replace(
            '.', '').replace('-', '')
        assert kwargs['params']['itensPorPagina'] == ITENS_POR_PAGINA
        assert kwargs['headers'] == SincronizadorComunicacoes.HEADERS

    # ----------------------------------------------- processo inexistente
    async def test_processo_inexistente_levanta_no_result_found(self):
        with pytest.raises(NoResultFound):
            await sincronizar_comunicacoes(processo_id=999)

        self.requests_get.assert_not_called()
        assert await self._listar_comunicacoes() == []

    # ------------------------------------------------------------ retry
    async def test_retenta_em_http_error_e_depois_sucede(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        resposta_erro = _resposta_djen([])
        resposta_erro.raise_for_status.side_effect = HTTPError('503')
        self.requests_get.side_effect = [
            resposta_erro,
            resposta_erro,
            _resposta_djen([_dados_comunicacao(1)]),
        ]

        await sincronizar_comunicacoes(processo.id)

        assert self.requests_get.call_count == 3
        assert len(await self._listar_comunicacoes()) == 1

    async def test_esgota_tentativas_e_levanta_retry_error(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        resposta_erro = _resposta_djen([])
        resposta_erro.raise_for_status.side_effect = HTTPError('500')
        self.requests_get.return_value = resposta_erro

        with pytest.raises(RetryError):
            await sincronizar_comunicacoes(processo.id)

        assert self.requests_get.call_count == 5
        assert await self._listar_comunicacoes() == []
        atualizado = await self._obter_processo(processo.id)
        assert atualizado.ultima_atualizacao is None

    async def test_erro_diferente_de_http_error_nao_e_retentado(self):
        processo = await self._criar_processo(NUMERO_CNJ)
        self.requests_get.side_effect = ValueError('inesperado')

        with pytest.raises(ValueError):
            await sincronizar_comunicacoes(processo.id)

        assert self.requests_get.call_count == 1

    # -------------------------------------------------- _obter_parametros
    async def test_obter_parametros(self):
        sincronizador = SincronizadorComunicacoes(processo_id=1)

        parametros = sincronizador._obter_parametros(NUMERO_CNJ, pagina=3)

        assert parametros['numeroProcesso'] == NUMERO_CNJ
        assert parametros['pagina'] == 3
        assert parametros['itensPorPagina'] == ITENS_POR_PAGINA
        assert 'dataDisponibilizacaoInicio' in parametros
        assert 'dataDisponibilizacaoFim' in parametros

    async def test_obter_parametros_pagina_padrao_e_1(self):
        sincronizador = SincronizadorComunicacoes(processo_id=1)

        assert sincronizador._obter_parametros(NUMERO_CNJ)['pagina'] == 1
