from datetime import date

import pytest

from tests.api.v1.routers.base_test import RouterBaseTest
from core.configs import settings


URL_BASE = f'{settings.API_PREFIX}/v1/comunicacoes/'


@pytest.mark.asyncio
class TestGetComunicacoes(RouterBaseTest):
    """Testes do endpoint GET / (lista paginada de comunicações)."""
    URL = URL_BASE

    NUMERO_CNJ = '0000001-23.2024.8.24.0001'
    OUTRO_NUMERO_CNJ = '0000002-45.2024.8.24.0001'

    # --------------------------------------------------------- caminho feliz
    async def test_retorna_200(self):
        response = await self.client.get(self.URL)

        assert response.status_code == 200

    async def test_banco_vazio_retorna_lista_vazia(self):
        response = await self.client.get(self.URL)

        body = response.json()
        assert body['items'] == []
        assert body['total'] == 0

    async def test_retorna_comunicacoes_cadastradas(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        await self._criar_varias_comunicacoes(processo.id, 3)

        response = await self.client.get(self.URL)

        body = response.json()
        assert body['total'] == 3
        assert len(body['items']) == 3

    async def test_item_possui_dados_da_comunicacao(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        criada = await self._criar_comunicacao(
            processo.id, djen_id=42, data=date(2024, 3, 15)
        )

        response = await self.client.get(self.URL)

        (item,) = response.json()['items']
        assert item['id'] == criada.id
        assert item['djen_id'] == criada.djen_id
        assert item['sigla_tribunal'] == criada.sigla_tribunal
        assert item['tipo_comunicacao'] == criada.tipo_comunicacao
        assert item['orgao_julgador'] == criada.orgao_julgador
        assert item['meio_publicacao'] == criada.meio_publicacao
        assert item['texto'] == criada.texto
        assert item['link_inteiro_teor'] == criada.link_inteiro_teor
        assert (item['data_disponibilizacao']
                == criada.data_disponibilizacao.isoformat())
        assert (item['criado_em']
                == criada.criado_em.replace(
                    tzinfo=settings.TIME_ZONE
                    ).isoformat()
                )

    # ------------------------------------------------------------ ordenação
    async def test_ordena_por_data_mais_recente_primeiro(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        await self._criar_comunicacao(processo.id, 1, date(2024, 1, 10))
        await self._criar_comunicacao(processo.id, 2, date(2024, 3, 10))
        await self._criar_comunicacao(processo.id, 3, date(2024, 2, 10))

        response = await self.client.get(self.URL)

        ids = [i['djen_id'] for i in response.json()['items']]
        assert ids == [2, 3, 1]

    async def test_ordenacao_independe_da_ordem_de_insercao(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        # inserção da mais nova para a mais antiga
        await self._criar_comunicacao(processo.id, 1, date(2024, 3, 10))
        await self._criar_comunicacao(processo.id, 2, date(2024, 2, 10))
        await self._criar_comunicacao(processo.id, 3, date(2024, 1, 10))

        response = await self.client.get(self.URL)

        ids = [i['djen_id'] for i in response.json()['items']]
        assert ids == [1, 2, 3]

    async def test_ordenacao_vale_entre_processos_diferentes(self):
        p1 = await self._criar_processo(self.NUMERO_CNJ)
        p2 = await self._criar_processo(self.OUTRO_NUMERO_CNJ)
        await self._criar_comunicacao(p1.id, 1, date(2024, 1, 10))
        await self._criar_comunicacao(p2.id, 2, date(2024, 3, 10))
        await self._criar_comunicacao(p1.id, 3, date(2024, 2, 10))

        response = await self.client.get(self.URL)

        ids = [i['djen_id'] for i in response.json()['items']]
        assert ids == [2, 3, 1]

    async def test_ordenacao_e_mantida_ao_paginar(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        await self._criar_varias_comunicacoes(
            processo.id, 5)  # djen_id 5 é o mais novo

        pagina_1 = await self.client.get(
            self.URL, params={'page': 1, 'page_size': 2}
        )
        pagina_2 = await self.client.get(
            self.URL, params={'page': 2, 'page_size': 2}
        )

        ids_1 = [i['djen_id'] for i in pagina_1.json()['items']]
        ids_2 = [i['djen_id'] for i in pagina_2.json()['items']]
        assert ids_1 == [5, 4]
        assert ids_2 == [3, 2]

    # ------------------------------------------------------ filtro processo_id
    async def test_filtra_por_processo_id(self):
        p1 = await self._criar_processo(self.NUMERO_CNJ)
        p2 = await self._criar_processo(self.OUTRO_NUMERO_CNJ)
        await self._criar_varias_comunicacoes(p1.id, 2, inicio=1)
        await self._criar_varias_comunicacoes(p2.id, 3, inicio=10)

        response = await self.client.get(
            self.URL, params={'processo_id': p2.id}
        )

        body = response.json()
        assert body['total'] == 3
        assert {i['djen_id'] for i in body['items']} == {10, 11, 12}

    async def test_sem_filtro_retorna_comunicacoes_de_todos_os_processos(self):
        p1 = await self._criar_processo(self.NUMERO_CNJ)
        p2 = await self._criar_processo(self.OUTRO_NUMERO_CNJ)
        await self._criar_varias_comunicacoes(p1.id, 2, inicio=1)
        await self._criar_varias_comunicacoes(p2.id, 3, inicio=10)

        response = await self.client.get(self.URL)

        assert response.json()['total'] == 5

    async def test_filtro_por_processo_sem_comunicacoes_retorna_vazio(self):
        p1 = await self._criar_processo(self.NUMERO_CNJ)
        p2 = await self._criar_processo(self.OUTRO_NUMERO_CNJ)
        await self._criar_varias_comunicacoes(p1.id, 2)

        response = await self.client.get(
            self.URL, params={'processo_id': p2.id}
        )

        assert response.status_code == 200
        body = response.json()
        assert body['items'] == []
        assert body['total'] == 0

    async def test_filtro_por_processo_inexistente_retorna_vazio(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        await self._criar_varias_comunicacoes(processo.id, 2)

        response = await self.client.get(self.URL, params={'processo_id': 999})

        assert response.status_code == 200
        assert response.json()['items'] == []

    async def test_filtro_mantem_ordenacao(self):
        p1 = await self._criar_processo(self.NUMERO_CNJ)
        p2 = await self._criar_processo(self.OUTRO_NUMERO_CNJ)
        await self._criar_comunicacao(p1.id, 1, date(2024, 1, 10))
        await self._criar_comunicacao(p2.id, 2, date(2024, 5, 10))
        await self._criar_comunicacao(p1.id, 3, date(2024, 3, 10))

        response = await self.client.get(
            self.URL, params={'processo_id': p1.id})

        ids = [i['djen_id'] for i in response.json()['items']]
        assert ids == [3, 1]

    async def test_filtro_combinado_com_paginacao(self):
        p1 = await self._criar_processo(self.NUMERO_CNJ)
        p2 = await self._criar_processo(self.OUTRO_NUMERO_CNJ)
        await self._criar_varias_comunicacoes(p1.id, 5, inicio=1)
        await self._criar_varias_comunicacoes(p2.id, 5, inicio=10)

        response = await self.client.get(
            self.URL, params={'processo_id': p1.id, 'page': 2, 'page_size': 2}
        )

        body = response.json()
        assert body['total'] == 5  # total respeita o filtro
        assert [i['djen_id'] for i in body['items']] == [3, 2]

    # ---------------------------------------------------------- valores padrão
    async def test_valores_padrao_sao_pagina_1_e_20_itens(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        await self._criar_varias_comunicacoes(processo.id, 25)

        response = await self.client.get(self.URL)

        body = response.json()
        assert body['page'] == 1
        assert body['page_size'] == 20
        assert len(body['items']) == 20
        assert body['total'] == 25

    # ------------------------------------------------------------ paginação
    async def test_page_size_limita_quantidade_de_itens(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        await self._criar_varias_comunicacoes(processo.id, 5)

        response = await self.client.get(self.URL, params={'page_size': 2})

        body = response.json()
        assert len(body['items']) == 2
        assert body['total'] == 5

    async def test_ultima_pagina_retorna_itens_restantes(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        await self._criar_varias_comunicacoes(processo.id, 5)

        response = await self.client.get(
            self.URL, params={'page': 3, 'page_size': 2}
        )

        assert len(response.json()['items']) == 1

    async def test_pagina_alem_do_total_retorna_lista_vazia(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        await self._criar_varias_comunicacoes(processo.id, 3)

        response = await self.client.get(
            self.URL, params={'page': 10, 'page_size': 2}
        )

        assert response.status_code == 200
        assert response.json()['items'] == []

    async def test_paginas_cobrem_todos_os_itens_sem_repeticao(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        ids = await self._criar_varias_comunicacoes(processo.id, 5)

        vistos = []
        for page in (1, 2, 3):
            response = await self.client.get(
                self.URL, params={'page': page, 'page_size': 2}
            )
            vistos += [i['djen_id'] for i in response.json()['items']]

        assert len(vistos) == len(set(vistos)) == 5
        assert set(vistos) == set(ids)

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
        response = await self.client.get(
            self.URL, params={'page': 'abc'})

        assert response.status_code == 422

    async def test_processo_id_nao_numerico_retorna_422(self):
        response = await self.client.get(
            self.URL, params={'processo_id': 'abc'})

        assert response.status_code == 422

    async def test_422_aponta_o_parametro_invalido(self):
        response = await self.client.get(
            self.URL, params={'processo_id': 'abc'})

        (erro,) = response.json()['detail']
        assert erro['loc'] == ['query', 'processo_id']


class TestGetComunicacao(RouterBaseTest):
    """Testes do endpoint GET /{comunicacao_id}."""

    URL = URL_BASE + '{comunicacao_id}'
    NUMERO_CNJ = '0000001-23.2024.8.24.0001'

    def _url(self, comunicacao_id: int | str | float = 1) -> str:
        return self.URL.format(comunicacao_id=comunicacao_id)

    # ---------------------------------------------------- comunicação existe
    async def test_comunicacao_existente_retorna_200(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        comunicacao = await self._criar_comunicacao(processo.id, 1)

        response = await self.client.get(self._url(comunicacao.id))

        assert response.status_code == 200

    async def test_retorna_dados_da_comunicacao(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        comunicacao = await self._criar_comunicacao(
            processo.id, djen_id=42, data=date(2024, 3, 15),
            link_inteiro_teor='https://exemplo.com/42',
        )

        response = await self.client.get(self._url(comunicacao.id))

        body = response.json()
        assert body['id'] == comunicacao.id
        assert body['djen_id'] == 42
        assert body['sigla_tribunal'] == 'TJSC'
        assert body['tipo_comunicacao'] == 'Intimação'
        assert body['orgao_julgador'] == '1ª Vara Cível'
        assert body['texto'] == 'texto 42'
        assert body['link_inteiro_teor'] == 'https://exemplo.com/42'
        assert body['data_disponibilizacao'] == '2024-03-15'
        assert body['link_certidao'] == (
            settings.DJEN_API_URL + '/' + comunicacao.djen_hash + '/certidao'
        )

    async def test_link_nulo_e_retornado_como_nulo(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        comunicacao = await self._criar_comunicacao(
            processo.id, 1, link_inteiro_teor=None
        )

        response = await self.client.get(self._url(comunicacao.id))

        assert response.json()['link_inteiro_teor'] is None

    async def test_retorna_apenas_a_comunicacao_solicitada(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        await self._criar_comunicacao(processo.id, 1)
        alvo = await self._criar_comunicacao(processo.id, 2)

        response = await self.client.get(self._url(alvo.id))

        body = response.json()
        assert body['id'] == alvo.id
        assert body['djen_id'] == 2

    async def test_url_usa_id_interno_e_nao_o_djen_id(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        # djen_id muito diferente do id interno
        comunicacao = await self._criar_comunicacao(
            processo.id, djen_id=987654
        )

        por_id = await self.client.get(self._url(comunicacao.id))
        por_djen_id = await self.client.get(self._url(987654))

        assert por_id.status_code == 200
        assert por_djen_id.status_code == 404

    async def test_consulta_nao_altera_o_banco(self):
        processo = await self._criar_processo(self.NUMERO_CNJ)
        comunicacao = await self._criar_comunicacao(processo.id, 1)

        await self.client.get(self._url(comunicacao.id))
        await self.client.get(self._url(comunicacao.id))

        assert await self._contar_processos() == 1
        assert await self._contar_comunicacoes() == 1

    # ------------------------------------------------ comunicação inexistente
    async def test_comunicacao_inexistente_retorna_404(self):
        response = await self.client.get(self._url(999))

        assert response.status_code == 404

    async def test_comunicacao_inexistente_retorna_detail_com_o_id(self):
        response = await self.client.get(self._url(999))

        assert response.json() == {
            'detail': 'Não existe comunicação com ID 999.'
        }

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
        assert erro['loc'] == ['path', 'comunicacao_id']
