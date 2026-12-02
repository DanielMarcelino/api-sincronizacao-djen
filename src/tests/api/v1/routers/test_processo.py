from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

from tests.api.v1.routers.base_test import RouterBaseTest
from core.configs import settings


URL_BASE = f'{settings.API_PREFIX}/v1/processos/'


@pytest.mark.asyncio
class TestPostProcesso(RouterBaseTest):
    """Testes do endpoint POST "/" de cadastro de processo."""

    URL = URL_BASE
    NUMERO_CNJ = '0000001-23.2024.8.24.0001'

    # Caminho do módulo do service, onde `sincronizar_comunicacoes` é importado
    PATH_SERVICE = 'api.v1.routers.processos.sincronizar_comunicacoes'

    @pytest_asyncio.fixture(autouse=True)
    async def mock_service(self, setup_api_client):
        """Realiza o mock do service `sincronizar_comunicacoes`
        """
        self.sincronizar_mock = AsyncMock()
        with patch(self.PATH_SERVICE, self.sincronizar_mock):
            yield

    # -------------------------------------------------------- novo processo
    async def test_cadastra_novo_processo_retorna_201(self):
        response = await self.client.post(
            self.URL, json={'numero_processo_cnj': self.NUMERO_CNJ}
        )

        assert response.status_code == 201
        body = response.json()
        assert body['numero_processo_cnj'] == self.NUMERO_CNJ
        assert 'id' in body

    async def test_novo_processo_e_persistido_no_banco(self):
        await self.client.post(
            self.URL, json={'numero_processo_cnj': self.NUMERO_CNJ})

        assert await self._contar_processos() == 1
        persistido = await self._obter_processo(1)

        # Persiste o número do processo sem a mascara CNJ
        assert persistido.numero_processo_cnj == self.NUMERO_CNJ.replace(
            '.', '').replace('-', '')

    async def test_novo_processo_agenda_sincronizacao_em_background(self):
        response = await self.client.post(
            self.URL, json={'numero_processo_cnj': self.NUMERO_CNJ}
        )

        self.sincronizar_mock.assert_awaited_once_with(
            processo_id=response.json()['id']
        )

    # ---------------------------------------------------- processo existente
    async def test_processo_existente_retorna_200(self):
        existente = await self._criar_processo(self.NUMERO_CNJ)

        response = await self.client.post(
            self.URL, json={'numero_processo_cnj': self.NUMERO_CNJ}
        )

        assert response.status_code == 200
        assert response.json()['id'] == existente.id
        assert response.json()['numero_processo_cnj'] == self.NUMERO_CNJ

    async def test_processo_existente_nao_duplica_registro(self):
        await self._criar_processo(self.NUMERO_CNJ)

        await self.client.post(
            self.URL, json={'numero_processo_cnj': self.NUMERO_CNJ})
        await self.client.post(
            self.URL, json={'numero_processo_cnj': self.NUMERO_CNJ})

        assert await self._contar_processos() == 1

    async def test_processo_existente_nao_agenda_sincronizacao(self):
        await self._criar_processo(self.NUMERO_CNJ)

        await self.client.post(
            self.URL, json={'numero_processo_cnj': self.NUMERO_CNJ})

        self.sincronizar_mock.assert_not_called()

    async def test_processos_diferentes_sao_cadastrados_separadamente(self):
        outro_numero = '0000002-45.2024.8.24.0001'

        r1 = await self.client.post(
            self.URL, json={'numero_processo_cnj': self.NUMERO_CNJ}
        )
        r2 = await self.client.post(
            self.URL, json={'numero_processo_cnj': outro_numero}
        )

        assert r1.status_code == r2.status_code == 201
        assert r1.json()['id'] != r2.json()['id']
        assert await self._contar_processos() == 2
        assert self.sincronizar_mock.await_count == 2

    # --------------------------------------------------------- validação
    async def test_body_vazio_retorna_422(self):
        response = await self.client.post(self.URL, json={})

        assert response.status_code == 422
        assert await self._contar_processos() == 0
        self.sincronizar_mock.assert_not_called()

    async def test_sem_body_retorna_422(self):
        response = await self.client.post(self.URL)

        assert response.status_code == 422

    async def test_numero_com_tipo_invalido_retorna_422(self):
        response = await self.client.post(
            self.URL, json={'numero_processo_cnj': {'invalido': True}}
        )

        assert response.status_code == 422


class TestPostSincronizarProcesso(RouterBaseTest):
    """Testes do endpoint POST /{processo_id}/sincronizar.
    """

    URL = f'{URL_BASE}{{processo_id}}/sincronizar'
    NUMERO_CNJ = '0000001-23.2024.8.24.0001'

    # Caminho do módulo do service, onde `sincronizar_comunicacoes` é importado
    PATH_SERVICE = 'api.v1.routers.processos.sincronizar_comunicacoes'

    MSG_SUCESSO = (
        'Sua solicitação de sincronização foi recebida '
        'com sucesso e está na fila de processamento.'
    )

    @pytest_asyncio.fixture(autouse=True)
    async def mock_service(self, setup_api_client):
        """Realiza o mock do service `sincronizar_comunicacoes`
        """
        self.sincronizar_mock = AsyncMock()
        with patch(self.PATH_SERVICE, self.sincronizar_mock):
            yield

    def _url(self, processo_id: int | str | float = 1) -> str:
        return self.URL.format(processo_id=processo_id)

    # ------------------------------------------------------ processo existe
    async def test_processo_existente_retorna_202(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        response = await self.client.post(self._url(processo.id))

        assert response.status_code == 202

    async def test_processo_existente_retorna_mensagem_de_confirmacao(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        response = await self.client.post(self._url(processo.id))

        assert response.json() == {'msg': self.MSG_SUCESSO}

    async def test_processo_existente_agenda_sincronizacao(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        await self.client.post(self._url(processo.id))

        self.sincronizar_mock.assert_awaited_once_with(
            processo_id=processo.id
        )

    async def test_agenda_sincronizacao_apenas_do_processo_solicitado(self):
        await self._criar_processo(self.NUMERO_CNJ)
        alvo = await self._criar_processo('0000002-45.2024.8.24.0001')

        await self.client.post(self._url(alvo.id))

        self.sincronizar_mock.assert_awaited_once_with(processo_id=alvo.id)

    async def test_nao_altera_registros_no_banco(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        await self.client.post(self._url(processo.id))

        assert await self._contar_processos() == 1

    async def test_chamadas_repetidas_agendam_uma_tarefa_por_chamada(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        r1 = await self.client.post(self._url(processo.id))
        r2 = await self.client.post(self._url(processo.id))

        assert r1.status_code == r2.status_code == 202
        assert self.sincronizar_mock.await_count == 2

    # --------------------------------------------------- processo inexistente
    async def test_processo_inexistente_retorna_404(self):
        response = await self.client.post(self._url(999))

        assert response.status_code == 404

    async def test_processo_inexistente_retorna_detail_com_o_id(self):
        response = await self.client.post(self._url(999))

        assert response.json() == {'detail': 'Não existe processo com ID 999.'}

    async def test_processo_inexistente_nao_agenda_sincronizacao(self):
        await self.client.post(self._url(999))

        self.sincronizar_mock.assert_not_called()

    async def test_id_de_outro_processo_nao_e_aceito_como_existente(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        response = await self.client.post(self._url(processo.id + 1))

        assert response.status_code == 404
        self.sincronizar_mock.assert_not_called()

    # ------------------------------------------------------------ validação
    async def test_id_nao_numerico_retorna_422(self):
        response = await self.client.post(self._url('abc'))

        assert response.status_code == 422
        self.sincronizar_mock.assert_not_called()

    async def test_id_decimal_retorna_422(self):
        response = await self.client.post(self._url('1.5'))

        assert response.status_code == 422
        self.sincronizar_mock.assert_not_called()

    # ------------------------------------------------------------- métodos
    async def test_metodo_get_nao_e_permitido(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        response = await self.client.get(self._url(processo.id))

        assert response.status_code == 405


class TestGetProcessos(RouterBaseTest):
    """Testes do endpoint GET / (lista paginada de processos)."""

    URL = URL_BASE

    def _numero(self, n: int) -> str:
        return f'{n:07d}-23.2024.8.24.0001'

    # --------------------------------------------------------- caminho feliz
    async def test_retorna_200(self):
        response = await self.client.get(self.URL)

        assert response.status_code == 200

    async def test_banco_vazio_retorna_lista_vazia(self):
        response = await self.client.get(self.URL)

        body = response.json()
        assert body['items'] == []
        assert body['total'] == 0

    async def test_retorna_processos_cadastrados(self):
        ids = await self._criar_varios_processos(3)

        response = await self.client.get(self.URL)

        body = response.json()
        assert body['total'] == 3
        assert {item['id'] for item in body['items']} == set(ids)

    async def test_item_possui_campos_do_processo_response(self):
        processo = await self._criar_processo(self._numero(1))

        response = await self.client.get(self.URL)

        (item,) = response.json()['items']
        assert item['id'] == processo.id
        assert item['numero_processo_cnj'] == self._numero(1)
        assert isinstance(item['criado_em'], str)
        assert isinstance(item['ultima_atualizacao'], None | str)

    # ---------------------------------------------------------- valores padrão
    async def test_valores_padrao_sao_pagina_1_e_20_itens(self):
        await self._criar_varios_processos(25)

        response = await self.client.get(self.URL)

        body = response.json()
        assert body['page'] == 1
        assert body['page_size'] == 20
        assert len(body['items']) == 20
        assert body['total'] == 25

    # ------------------------------------------------------------ paginação
    async def test_page_size_limita_quantidade_de_itens(self):
        await self._criar_varios_processos(5)

        response = await self.client.get(self.URL, params={'page_size': 2})

        body = response.json()
        assert len(body['items']) == 2
        assert body['total'] == 5

    async def test_ultima_pagina_retorna_itens_restantes(self):
        await self._criar_varios_processos(5)

        response = await self.client.get(
            self.URL, params={'page': 3, 'page_size': 2}
        )

        assert len(response.json()['items']) == 1

    async def test_pagina_alem_do_total_retorna_lista_vazia(self):
        await self._criar_varios_processos(3)

        response = await self.client.get(
            self.URL, params={'page': 10, 'page_size': 2}
        )

        assert response.status_code == 200
        body = response.json()
        assert body['items'] == []
        assert body['total'] == 3

    async def test_paginas_nao_se_repetem_e_cobrem_todos_os_itens(self):
        ids = await self._criar_varios_processos(5)

        vistos = []
        for page in (1, 2, 3):
            response = await self.client.get(
                self.URL, params={'page': page, 'page_size': 2}
            )
            vistos += [i['id'] for i in response.json()['items']]

        assert len(vistos) == len(set(vistos)) == 5
        assert set(vistos) == set(ids)

    async def test_page_e_page_size_sao_refletidos_na_resposta(self):
        await self._criar_varios_processos(5)

        response = await self.client.get(
            self.URL, params={'page': 2, 'page_size': 2}
        )

        body = response.json()
        assert body['page'] == 2
        assert body['page_size'] == 2

    # ---------------------------------------------------- limites de page_size
    async def test_page_size_maximo_100_e_aceito(self):
        response = await self.client.get(self.URL, params={'page_size': 100})

        assert response.status_code == 200

    async def test_page_size_101_retorna_422(self):
        response = await self.client.get(self.URL, params={'page_size': 101})

        assert response.status_code == 422

    async def test_page_size_zero_retorna_422(self):
        response = await self.client.get(self.URL, params={'page_size': 0})

        assert response.status_code == 422

    async def test_page_size_negativo_retorna_422(self):
        response = await self.client.get(self.URL, params={'page_size': -1})

        assert response.status_code == 422

    # --------------------------------------------------------- limites de page
    async def test_page_zero_retorna_422(self):
        response = await self.client.get(self.URL, params={'page': 0})

        assert response.status_code == 422

    async def test_page_negativa_retorna_422(self):
        response = await self.client.get(self.URL, params={'page': -1})

        assert response.status_code == 422

    # ------------------------------------------------------- tipos inválidos
    async def test_page_nao_numerica_retorna_422(self):
        response = await self.client.get(self.URL, params={'page': 'abc'})

        assert response.status_code == 422

    async def test_page_size_nao_numerico_retorna_422(self):
        response = await self.client.get(self.URL, params={'page_size': 'abc'})

        assert response.status_code == 422

    async def test_422_aponta_o_parametro_invalido(self):
        response = await self.client.get(self.URL, params={'page': 0})

        (erro,) = response.json()['detail']
        assert erro['loc'] == ['query', 'page']


class TestGetProcesso(RouterBaseTest):
    """Testes do endpoint GET /{processo_id}."""

    URL = URL_BASE + '{processo_id}'

    NUMERO_CNJ = '0000001-23.2024.8.24.0001'
    OUTRO_NUMERO_CNJ = '0000002-45.2024.8.24.0001'

    def _url(self, processo_id: int | str | float = 1) -> str:
        return self.URL.format(processo_id=processo_id)

    # ------------------------------------------------------ processo existe
    async def test_processo_existente_retorna_200(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        response = await self.client.get(self._url(processo.id))

        assert response.status_code == 200

    async def test_retorna_dados_do_processo(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        response = await self.client.get(self._url(processo.id))

        body = response.json()
        assert body['id'] == processo.id
        assert body['numero_processo_cnj'] == self.NUMERO_CNJ
        assert isinstance(body['criado_em'], str)
        assert isinstance(body['ultima_atualizacao'], None | str)

    async def test_retorna_apenas_o_processo_solicitado(self):
        await self._criar_processo(self.NUMERO_CNJ)
        alvo = await self._criar_processo(self.OUTRO_NUMERO_CNJ)

        response = await self.client.get(self._url(alvo.id))

        body = response.json()
        assert body['id'] == alvo.id
        assert body['numero_processo_cnj'] == self.OUTRO_NUMERO_CNJ

    async def test_consulta_nao_altera_o_banco(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        await self.client.get(self._url(processo.id))
        await self.client.get(self._url(processo.id))

        assert await self._contar_processos() == 1

    # --------------------------------------------------- processo inexistente
    async def test_processo_inexistente_retorna_404(self):
        response = await self.client.get(self._url(999))

        assert response.status_code == 404

    async def test_processo_inexistente_retorna_detail_com_o_id(self):
        response = await self.client.get(self._url(999))

        assert response.json() == {'detail': 'Não existe processo com ID 999.'}

    async def test_banco_vazio_retorna_404(self):
        response = await self.client.get(self._url(1))

        assert response.status_code == 404

    async def test_id_zero_retorna_404(self):
        response = await self.client.get(self._url(0))

        assert response.status_code == 404

    async def test_id_negativo_retorna_404(self):
        response = await self.client.get(self._url(-1))

        assert response.status_code == 404

    # ------------------------------------------------------------ validação
    async def test_id_nao_numerico_retorna_422(self):
        response = await self.client.get(self._url('abc'))

        assert response.status_code == 422

    async def test_id_decimal_retorna_422(self):
        response = await self.client.get(self._url('1.5'))

        assert response.status_code == 422

    async def test_422_aponta_o_parametro_invalido(self):
        response = await self.client.get(self._url('abc'))

        (erro,) = response.json()['detail']
        assert erro['loc'] == ['path', 'processo_id']


class TestDeleteProcesso(RouterBaseTest):
    """Testes do endpoint DELETE /{processo_id}."""

    URL = URL_BASE + '{processo_id}'

    NUMERO_CNJ = '0000001-23.2024.8.24.0001'
    OUTRO_NUMERO_CNJ = '0000002-45.2024.8.24.0001'

    def _url(self, processo_id: int | str | float = 1) -> str:
        return self.URL.format(processo_id=processo_id)

    # ------------------------------------------------------ processo existe
    async def test_processo_existente_retorna_204(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        response = await self.client.delete(self._url(processo.id))

        assert response.status_code == 204

    async def test_resposta_204_nao_tem_corpo(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        response = await self.client.delete(self._url(processo.id))

        assert response.content == b''

    async def test_processo_e_removido_do_banco(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        await self.client.delete(self._url(processo.id))

        assert not await self._existe_processo(processo.id)
        assert await self._contar_processos() == 0

    async def test_apos_apagar_consulta_individual_retorna_404(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        await self.client.delete(self._url(processo.id))
        response = await self.client.get(self._url(processo.id))

        assert response.status_code == 404

    async def test_apaga_apenas_o_processo_solicitado(self):
        mantido = await self._criar_processo(self.NUMERO_CNJ)
        alvo = await self._criar_processo(self.OUTRO_NUMERO_CNJ)

        await self.client.delete(self._url(alvo.id))

        assert not await self._existe_processo(alvo.id)
        assert await self._existe_processo(mantido.id)
        assert await self._contar_processos() == 1

    async def test_apagar_duas_vezes_retorna_404_na_segunda(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        r1 = await self.client.delete(self._url(processo.id))
        r2 = await self.client.delete(self._url(processo.id))

        assert r1.status_code == 204
        assert r2.status_code == 404

    # ------------------------------------------------ comunicações vinculadas
    async def test_apagar_processo_remove_suas_comunicacoes(self):
        """Depende de cascade no model (ver observação abaixo)."""
        processo = await self._criar_processo(self.NUMERO_CNJ)
        await self._criar_comunicacao(processo.id, djen_id=1)
        await self._criar_comunicacao(processo.id, djen_id=2)

        response = await self.client.delete(self._url(processo.id))

        assert response.status_code == 204
        assert await self._contar_comunicacoes() == 0

    async def test_apagar_processo_preserva_comunicacoes_de_outros(self):
        apagado = await self._criar_processo(self.NUMERO_CNJ)
        mantido = await self._criar_processo(self.OUTRO_NUMERO_CNJ)
        await self._criar_comunicacao(apagado.id, djen_id=1)
        await self._criar_comunicacao(mantido.id, djen_id=2)

        await self.client.delete(self._url(apagado.id))

        assert await self._contar_comunicacoes() == 1

    # --------------------------------------------------- processo inexistente
    async def test_processo_inexistente_retorna_404(self):
        response = await self.client.delete(self._url(999))

        assert response.status_code == 404

    async def test_processo_inexistente_retorna_detail_com_o_id(self):
        response = await self.client.delete(self._url(999))

        assert response.json() == {'detail': 'Não existe processo com ID 999.'}

    async def test_processo_inexistente_nao_altera_o_banco(self):
        await self._criar_processo(self.NUMERO_CNJ)

        await self.client.delete(self._url(999))

        assert await self._contar_processos() == 1

    async def test_id_zero_retorna_404(self):
        response = await self.client.delete(self._url(0))

        assert response.status_code == 404

    async def test_id_negativo_retorna_404(self):
        response = await self.client.delete(self._url(-1))

        assert response.status_code == 404

    # ------------------------------------------------------------ validação
    async def test_id_nao_numerico_retorna_422(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)

        response = await self.client.delete(self._url('abc'))

        assert response.status_code == 422
        assert await self._existe_processo(processo.id)

    async def test_id_decimal_retorna_422(self):
        response = await self.client.delete(self._url('1.5'))

        assert response.status_code == 422
