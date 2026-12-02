from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

from core.configs import settings
from tests.api.v1.routers.base_test import RouterBaseTest


@pytest.mark.asyncio
class TestPostProcesso(RouterBaseTest):
    """Testes do endpoint POST "/" de cadastro de processo."""

    NUMERO_CNJ = '0000001-23.2024.8.24.0001'
    URL = f'{settings.API_PREFIX}/v1/processos/'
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

    NUMERO_CNJ = '0000001-23.2024.8.24.0001'
    URL = (f'{settings.API_PREFIX}/v1/processos/'
           '{processo_id}/sincronizar')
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
