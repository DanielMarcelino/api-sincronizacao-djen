from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

from core.configs import settings
from tests.api.v1.routers.base_test import RouterBaseTest


@pytest.mark.asyncio
class TestPostProcesso(RouterBaseTest):
    """Testes do endpoint POST de cadastro de processo."""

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
