import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from core.deps import get_db_session
from api.v1.api import app
from tests.base_test import BaseTest


@pytest.mark.asyncio
class RouterBaseTest(BaseTest):
    """Base reutilizável de recursos para construir
    casos de testes dos routers.

    Extende a implementação de tests.base_test.BaseTest e adiciona
    o setup do client para acessar a api.
    """
    @pytest_asyncio.fixture(autouse=True)
    async def setup_api_client(self, setup):
        """Cria client de acesso à API e sobrescreve a
        dependencia "get_db_session" para utilizar o banco na memória.

        Depende do fixture `setup` da BaseTest, que cria o banco.
        """

        async def override_get_db_session():
            async with self.db_session_factory() as session:
                yield session

        app.dependency_overrides[get_db_session] = override_get_db_session

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url='http://test'
        ) as client:
            self.client = client
            yield

        app.dependency_overrides.clear()
