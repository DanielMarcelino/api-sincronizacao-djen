# Monitor de Processos e Comunicações do DJEN

API REST para cadastrar números de processos judiciais (padrão CNJ) e sincronizar, em segundo plano, as comunicações publicadas no DJEN (Diário de Justiça Eletrônico Nacional).

O projeto foi desenvolvido como teste prático para concorrer à vaga de Desenvolvedor de Software na empresa GnTech.


**Sumário**

- [1. Visão geral](#1-visão-geral)
- [2. Stack](#2-stack)
- [3. Arquitetura em camadas](#3-arquitetura-em-camadas)
  - [3.1 Apresentação: api/ e schemas/](#31-apresentação-api-e-schemas)
  - [3.2 Serviço: services/](#32-serviço-services)
  - [3.3 Persistência: models/](#33-persistência-models)
  - [3.4 Núcleo: core/](#34-núcleo-core)
  - [3.5 Por que essa separação](#35-por-que-essa-separação)
- [4. Endpoints](#4-endpoints)
  - [Processos](#processos)
  - [Comunicações](#comunicações)
  - [Paginação](#paginação)
  - [Exemplo](#exemplo)
- [5. Fluxo de sincronização](#5-fluxo-de-sincronização)
  - [API pública do DJEN](#api-pública-do-djen)
  - [Como obter processos para testar](#como-obter-processos-para-testar)
- [6. Decisões de projeto](#6-decisões-de-projeto)
- [7. Como executar](#7-como-executar)
  - [Pré-requisitos](#pré-requisitos)
  - [Instalação](#instalação)
  - [Configuração](#configuração)
  - [Execução](#execução)
  - [Serviços do Docker Compose](#serviços-do-docker-compose)
  - [Banco de dados e persistência](#banco-de-dados-e-persistência)
- [8. Testes](#8-testes)
- [9. Estrutura de pastas](#9-estrutura-de-pastas)
- [10. Próximos passos](#10-próximos-passos)
  - [10.1 Sincronização em um worker separado da API](#101-sincronização-em-um-worker-separado-da-api)
  - [10.2 Sincronização diária automática de todos os processos](#102-sincronização-diária-automática-de-todos-os-processos)
  - [10.3 Autenticação, vínculo com usuários e notificação por webhook](#103-autenticação-vínculo-com-usuários-e-notificação-por-webhook)
  - [10.4 Mais dados das publicações: partes e advogados](#104-mais-dados-das-publicações-partes-e-advogados)
  - [10.5 Cadastro de OABs de advogados](#105-cadastro-de-oabs-de-advogados)


## 1. Visão geral

O sistema resolve um problema simples: acompanhar publicações de processos sem consultar o DJEN manualmente.

1. O usuário cadastra o número de um processo.
2. A API responde imediatamente e agenda uma tarefa em segundo plano.
3. A tarefa consulta a API pública do DJEN, percorre todas as páginas de resultados e grava apenas as comunicações ainda desconhecidas.
4. As comunicações ficam disponíveis para consulta, ordenadas da mais recente para a mais antiga.

## 2. Stack

| Camada técnica | Tecnologia |
| --- | --- |
| Framework web | FastAPI |
| Banco de dados | SQLAlchemy 2.0 assíncrono (PostgreSQL em produção) |
| Validação e serialização | Pydantic |
| Cliente HTTP | requests |
| Resiliência | tenacity (retry com backoff exponencial) |
| Testes | pytest, pytest-asyncio, httpx, aiosqlite |

## 3. Arquitetura em camadas

O projeto separa responsabilidades em camadas. Cada camada só depende das camadas abaixo dela, nunca das acima.

```
Cliente HTTP
     |
     v
+-----------------------------+
|  Apresentação (routers)     |  validação de entrada, status HTTP, serialização
+-----------------------------+
|  Serviço (services)         |  regras de negócio e integração com o DJEN
+-----------------------------+
|  Persistência (models/DB)   |  entidades, sessão e acesso ao banco
+-----------------------------+
|  Núcleo (core)              |  configurações, sessão, dependências
+-----------------------------+
```

| Camada | Pasta | Arquivos |
| --- | --- | --- |
| Apresentação | `api/`, `schemas/` | `api/v1/api.py`, `api/v1/routers/processos.py`, `api/v1/routers/comunicacoes.py`, `schemas/processo.py`, `schemas/comunicacao.py`, `schemas/paginate.py` |
| Serviço | `services/` | `sincronizador.py` |
| Persistência | `models/` | `base_model.py`, `processo.py`, `comunicacao.py` |
| Núcleo | `core/` | `configs.py`, `database.py`, `deps.py` |
| Ponto de entrada | raiz | `main.py` |

### 3.1 Apresentação: `api/` e `schemas/`

Responsável por tudo que diz respeito ao protocolo HTTP.

- Define as rotas em `api/v1/routers/` (`processos.py` e `comunicacoes.py`), reunidas por `api/v1/api.py`, com seus parâmetros (`Path`, `Query`) e códigos de status.
- Valida a entrada e serializa a saída com os schemas Pydantic de `schemas/` (`ProcessoCreate`, `ProcessoResponse`, `ComunicacaoResponse`).
- Padroniza a listagem paginada com `PaginatedResponse` e a função `paginate` (`schemas/paginate.py`).
- Converte condições de negócio em respostas HTTP (por exemplo, `404` quando o recurso não existe).
- Dispara a tarefa em segundo plano com `BackgroundTasks`, sem esperar sua conclusão.

### 3.2 Serviço: `services/`

Responsável pela regra de negócio, sem conhecer HTTP de entrada.

`SincronizadorComunicacoes` (em `services/sincronizador.py`) orquestra a sincronização:

1. Carrega o processo e os `djen_id` das comunicações já armazenadas.
2. Consulta o DJEN página a página (99 itens por página).
3. Filtra somente as comunicações novas (deduplicação por `djen_id`).
4. Normaliza os campos (remove espaços, converte datas) e grava em lote.
5. Atualiza `ultima_atualizacao` do processo.

A chamada ao DJEN usa retry com backoff exponencial (até 5 tentativas) para erros HTTP. A função `sincronizar_comunicacoes(processo_id)` é o ponto de entrada usado pelos endpoints.

### 3.3 Persistência: `models/`

Entidades mapeadas com SQLAlchemy em `models/`. O `base_model.py` concentra a base declarativa compartilhada, da qual os demais models herdam.

- `ProcessoModel`: número CNJ do processo, data de criação e `ultima_atualizacao`.
- `ComunicacaoModel`: dados da publicação (`djen_id`, `djen_hash`, tribunal, órgão julgador, tipo, meio, texto, link do inteiro teor e data de disponibilização), vinculada ao processo por chave estrangeira.

O acesso ao banco é feito sempre por sessões assíncronas (`AsyncSession`).

### 3.4 Núcleo: `core/`

Infraestrutura compartilhada.

- `configs.py`: configurações da aplicação (URL da API do DJEN, fuso horário, prefixo da API).
- `database.py`: engine e fábrica de sessões.
- `deps.py`: dependência `get_db_session`, injetada nos endpoints pelo sistema de `Depends` do FastAPI.

### 3.5 Por que essa separação

- **Testabilidade:** a dependência de banco é injetada, então os testes a substituem por um SQLite em memória sem alterar o código.
- **Manutenção:** uma mudança no contrato HTTP não afeta a regra de negócio, e uma mudança na fonte de dados (outra API de publicações) fica restrita ao serviço.
- **Respostas rápidas:** a sincronização, que depende de rede externa e pode demorar, roda fora do ciclo da requisição.

## 4. Endpoints

### Processos

| Método | Rota | Descrição | Respostas |
| --- | --- | --- | --- |
| POST | `/processos/` | Cadastra um processo e agenda a sincronização | `201` criado, `200` já existente, `422` |
| GET | `/processos/` | Lista paginada de processos | `200`, `422` |
| GET | `/processos/{processo_id}` | Consulta um processo | `200`, `404`, `422` |
| DELETE | `/processos/{processo_id}` | Remove um processo | `204`, `404`, `422` |
| POST | `/processos/{processo_id}/sincronizar` | Dispara nova sincronização em segundo plano | `202`, `404`, `422` |
|  |  |  |  |

### Comunicações

| Método | Rota | Descrição | Respostas |
| --- | --- | --- | --- |
| GET | `/comunicacoes/` | Lista paginada, mais recentes primeiro. Filtro opcional `processo_id` | `200`, `422` |
| GET | `/comunicacoes/{comunicacao_id}` | Consulta uma comunicação | `200`, `404`, `422` |

### Paginação

As listagens aceitam:

- `page` (padrão `1`, mínimo `1`)
- `page_size` (padrão `20`, entre `1` e `100`)

As rotas acima são relativas ao prefixo `http://localhost:8000/api/v1`. A documentação interativa (OpenAPI/Swagger UI) fica disponível em `http://localhost:8000/docs`.

### Exemplo

```bash
curl -X POST http://localhost:8000/api/v1/processos/ \
  -H 'Content-Type: application/json' \
  -d '{"numero_processo_cnj": "0000001-23.2024.8.24.0001"}'
```

## 5. Fluxo de sincronização

```
POST /processos/            POST /processos/{id}/sincronizar
        |                              |
        v                              v
  grava processo              verifica se existe
        |                              |
        +--------------+---------------+
                       v
        BackgroundTasks.add_task(sincronizar_comunicacoes)
                       |   (a resposta HTTP já foi enviada)
                       v
        carrega processo e ids já armazenados
                       |
                       v
        consulta DJEN pagina 1 (retry em caso de HTTPError)
                       |
                       v
        consulta paginas 2..N
                       |
                       v
        filtra novas -> normaliza -> grava em lote
                       |
                       v
        atualiza ultima_atualizacao do processo
```

### API pública do DJEN

As comunicações vêm da API pública do DJEN, documentada oficialmente em [comunicaapi.pje.jus.br/swagger](https://comunicaapi.pje.jus.br/swagger/index.html). O projeto a consome sem credenciais, e a URL de consulta é configurada em `DJEN_API_URL` (`core/configs.py`).

A sincronização usa estes parâmetros de consulta:

| Parâmetro | Uso no projeto |
| --- | --- |
| `numeroProcesso` | Número CNJ do processo cadastrado |
| `dataDisponibilizacaoInicio` e `dataDisponibilizacaoFim` | Intervalo de datas de disponibilização da busca |
| `pagina` | Página de resultados, a partir de 1 |
| `itensPorPagina` | Itens por página (o projeto usa 99) |

A resposta traz o total de publicações (`count`) e a lista da página (`items`), que o serviço percorre página a página.

### Como obter processos para testar

Para testar a API, é preciso um número de processo que tenha comunicações publicadas no DJEN. Dá para encontrá-lo no portal oficial:

1. Acesse o [portal do DJEN](https://comunica.pje.jus.br/).
2. Selecione um estado ou tribunal.
3. Filtre por uma data de um dia útil.
4. Copie o número de um processo dos resultados.
5. Cadastre o número com `POST /processos/`. Após alguns instantes, as publicações ficam disponíveis em `GET /comunicacoes/?processo_id=<id>`.

## 6. Decisões de projeto

- **Processamento em segundo plano:** o cadastro responde na hora; a busca no DJEN, que pode ser lenta ou instável, não bloqueia o cliente.
- **Idempotência no cadastro:** cadastrar o mesmo número duas vezes retorna o registro existente (`200`) em vez de duplicar.
- **Deduplicação por `djen_id`:** a sincronização pode ser executada quantas vezes for necessário sem criar duplicatas.
- **Retry com backoff exponencial:** absorve falhas temporárias da API pública.
- **Ordenação por data de disponibilização:** a listagem de comunicações exibe primeiro o que é mais recente, que é o que o usuário normalmente procura.
- **Código assíncrono de ponta a ponta:** sessão de banco e endpoints são assíncronos.

## 7. Como executar

### Pré-requisitos

- Docker e Docker Compose v2
- Não é necessário instalar Python nem PostgreSQL na máquina: ambos rodam em contêineres

### Instalação

```bash
git clone https://github.com/DanielMarcelino/djen-sync-api.git
cd djen-sync-api.git
```

### Configuração

As variáveis ficam na seção `environment` do `docker-compose.yml`. A API lê `DB_URL`; o banco lê `POSTGRES_USER`, `POSTGRES_PASSWORD` e `POSTGRES_DB`. Usuário, senha e nome do banco precisam ser iguais nos dois serviços, e o host na `DB_URL` é o nome do serviço (`djen-sync-db`), não `localhost`.

```yaml
# serviço djen-sync-api
environment:
  DB_URL: "postgresql+asyncpg://postgres:<senha>@djen-sync-db:5432/djen_sync"
```

O arquivo de exemplo traz a senha escrita diretamente no compose. Fora de um ambiente de demonstração, mova-a para um arquivo `.env` ignorado pelo Git e referencie-a como `${DB_PASSWORD}` nos dois serviços.

### Execução

```bash
docker compose up --build
```

A API sobe em `http://localhost:8000` e responde sob o prefixo `http://localhost:8000/api/v1`.

Comandos úteis:

```bash
docker compose up --build -d              # sobe em segundo plano
docker compose logs -f djen-sync-api      # acompanha os logs da API
docker compose exec djen-sync-db psql -U postgres -d djen_sync   # acessa o banco
docker compose down                       # para os contêineres (dados preservados)
```
### Documentação OpenAPI (Swagger UI)

A documentação OpenAPI (Swagger UI) fica em `http://localhost:8000/docs`. O contêiner da API só inicia depois que o healthcheck do PostgreSQL passa.

### Serviços do Docker Compose

| Serviço | Imagem | Porta | Função |
| --- | --- | --- | --- |
| `djen-sync-api` | build local (`Dockerfile`) | 8000 publicada no host | API FastAPI executada com `uvicorn main:app --host 0.0.0.0 --port 8000` |
| `djen-sync-db` | `postgres:16-alpine` | 5432, só na rede interna | Banco PostgreSQL |

### Banco de dados e persistência

- **Healthcheck:** `pg_isready` a cada 5 s, com até 5 tentativas. A API declara `depends_on` com `service_healthy`, o que evita erros de conexão na partida.
- **Persistência:** os dados ficam em `./postgresql/data/`, preservados entre reinícios.
- **Criação do esquema:** `./postgresql/init/01-create-tables.sql` é executado pelo PostgreSQL automaticamente, mas só na primeira inicialização, quando o diretório de dados está vazio. Para aplicar mudanças nesse script, rode `docker compose down` e apague `./postgresql/data/`.
- **Sincronia com os models:** como o esquema vem desse SQL, ele precisa acompanhar as alterações em `ProcessoModel` e `ComunicacaoModel`.
- **Fuso horário e reinício:** o banco usa `TZ=America/Sao_Paulo` e `restart: unless-stopped`.

## 8. Testes

Os testes ficam em `tests/` e espelham a estrutura da aplicação: `tests/api/v1/routers/` cobre os endpoints de processos e comunicações, e `tests/services/` cobre o sincronizador. As classes herdam de `BaseTest` (`tests/base_test.py`), que cria, para cada teste, um banco SQLite em memória isolado; `tests/api/v1/routers/base_test.py` é a base específica dos testes de endpoints. A dependência `get_db_session` é substituída pelo banco de teste, e chamadas externas (DJEN e tarefas em segundo plano) são simuladas com mocks, então a suíte roda sem rede e sem PostgreSQL.

```bash
docker compose run --build --no-deps --rm djen-sync-api tox -v 
```

O comando executa os testes pelo tox (definido em `tox.ini`) dentro do contêiner da API, com saída detalhada (`-v`), e remove o contêiner ao final (`--rm`). A execução dos testes utiliza o SQLite como banco de dados em memória.

O que é coberto:

- **Endpoints:** caminho feliz, recurso inexistente (`404`), validação de parâmetros (`422`), paginação, ordenação, filtros e agendamento da tarefa em segundo plano.
- **Serviço de sincronização:** gravação e normalização dos campos, deduplicação, paginação do DJEN, retry (sucesso após falha e esgotamento das tentativas) e processo inexistente.

## 9. Estrutura de pastas

Estrutura do repositório, organizada pelas camadas descritas na seção 3.

```
.
├── api/                          # apresentação
│   ├── __init__.py
│   └── v1/
│       ├── __init__.py
│       ├── api.py                # reúne os routers da v1
│       └── routers/
│           ├── __init__.py
│           ├── processos.py
│           └── comunicacoes.py
├── schemas/                      # apresentação: contratos de entrada e saída
│   ├── __init__.py
│   ├── paginate.py
│   ├── processo.py
│   └── comunicacao.py
├── services/                     # serviço: integração com o DJEN e regras de negócio
│   ├── __init__.py
│   └── sincronizador.py
├── models/                       # persistência: entidades SQLAlchemy
│   ├── __init__.py
│   ├── base_model.py
│   ├── processo.py
│   └── comunicacao.py
├── core/                         # núcleo: configurações, banco, dependências
│   ├── __init__.py
│   ├── configs.py
│   ├── database.py
│   └── deps.py
├── tests/
│   ├── __init__.py
│   ├── base_test.py              # BaseTest: banco em memória e helpers
│   ├── api/
│   │   └── v1/
│   │       └── routers/
│   │           ├── base_test.py  # RouterBaseTest: sobrescrita de depencias
│   │           ├── test_processo.py
│   │           └── test_comunicacoes.py
│   └── services/
│       └── test_sincronizador.py
├── requirements/
│   ├── base.txt
│   ├── _base.txt
│   ├── test.txt
│   └── _teste.txt
├── postgresql/
│   ├── data/                     # volume do banco (não versionado)
│   └── init/
│       └── 01-create-tables.sql  # criação do esquema
├── Dockerfile
├── docker-compose.yml
├── tox.ini
├── .coveragerc
└── main.py
```

| Arquivo | Função |
| --- | --- |
| `main.py` | Ponto de entrada da aplicação FastAPI |
| `requirements/` | Dependências separadas em arquivos de base e de teste |
| `tox.ini` | Ambientes de teste, incluindo `coverage` |
| `.coveragerc` | Configuração da medição de cobertura |
| `Dockerfile` e `docker-compose.yml` | Imagem da API e orquestração com o PostgreSQL |
| `postgresql/init/` | Script SQL de criação do esquema |

## 10. Próximos passos

Evoluções previstas para transformar o projeto em um serviço de monitoramento completo. A ordem abaixo é a sugerida para implementação: o worker e a rotina diária são a base para as notificações e para a busca por OAB.

### 10.1 Sincronização em um worker separado da API

Hoje a sincronização roda no mesmo processo da API, via `BackgroundTasks`. Se o contêiner reinicia, a tarefa em andamento se perde, e a busca no DJEN disputa recursos com as requisições HTTP.

A proposta é mover a execução para um worker dedicado que consome uma fila, usando RQ com Redis (mais simples e nativo em Python) ou RabbitMQ (mais robusto em roteamento e garantias de entrega). A API passa a apenas publicar o `processo_id` na fila e responder `202`.

- **Ganhos:** tarefas persistidas, retentativas controladas, escala horizontal dos workers e monitoramento da fila.
- **No Docker Compose:** novos serviços para o broker (`redis` ou `rabbitmq`) e para o worker, que reaproveita a imagem da API com outro comando de inicialização.
- **Código:** `SincronizadorComunicacoes` permanece como está; só muda quem o chama.

### 10.2 Sincronização diária automática de todos os processos

Uma rotina agendada, executada uma vez por dia, enfileira a sincronização de todos os processos cadastrados, sem depender de uma chamada manual ao endpoint.

- **Agendamento:** scheduler do próprio RQ, Celery beat ou um serviço de cron no Compose, conforme a tecnologia escolhida em 10.1.
- **Um job por processo:** isola falhas, de modo que o erro em um processo não interrompe os demais.
- **Respeito à API do DJEN:** espaçar as requisições e limitar a concorrência dos workers.
- **Busca incremental:** consultar a partir de `ultima_atualizacao` em vez de todo o histórico, reduzindo o volume de chamadas.
- **Sem execuções concorrentes:** um lock por processo evita sincronizações simultâneas do mesmo registro (agendada e manual).

### 10.3 Autenticação, vínculo com usuários e notificação por webhook

Adicionar autenticação (por exemplo, OAuth2 com JWT no FastAPI) e um cadastro de usuários. O processo cadastrado passa a ser vinculado ao usuário que o acompanha.

- **Vínculo:** relação muitos-para-muitos entre usuário e processo, pois vários usuários podem acompanhar o mesmo número. Assim, o processo é sincronizado uma única vez.
- **Isolamento:** cada usuário consulta e remove apenas os seus vínculos; o `DELETE` passa a desfazer o vínculo e só apaga o processo quando ninguém mais o acompanha.
- **Webhook:** o usuário informa uma URL de postback. Quando uma sincronização encontra comunicações novas, o worker envia um `POST` com o processo e as novas publicações.
- **Confiabilidade da entrega:** assinatura HMAC no cabeçalho para autenticar a origem, timeout, retry com backoff e registro do histórico de entregas.

### 10.4 Mais dados das publicações: partes e advogados

Hoje são armazenados apenas os dados básicos de cada comunicação. O próximo passo é capturar também as partes e os advogados informados nas publicações, conforme os campos disponíveis na resposta do DJEN (a confirmar no contrato da API).

- **Modelagem:** novas entidades relacionadas à comunicação (por exemplo, `parte` e `advogado`), com nome, tipo de participação e, no caso de advogados, a OAB.
- **API:** os dados passam a ser expostos nas respostas de comunicação e permitem filtros de consulta.
- **Reprocessamento:** guardar o JSON original de cada comunicação permite extrair novos campos no futuro sem consultar o DJEN de novo.
- **Banco:** exige alteração do script de criação do esquema ou migrações versionadas.

### 10.5 Cadastro de OABs de advogados

Permitir cadastrar a OAB (número e UF) de advogados e buscar no DJEN as comunicações vinculadas a cada uma, sem que o processo precise ter sido cadastrado antes.

- **Nova entidade:** `oab`, vinculada ao usuário que a cadastrou (depende de 10.3).
- **Sincronização por OAB:** reaproveita a fila e o agendamento diário de 10.1 e 10.2, com um job por OAB.
- **Decisão em aberto:** hoje toda comunicação pertence a um processo cadastrado. Para comunicações encontradas por OAB, é preciso decidir entre criar o processo automaticamente ou permitir comunicações sem processo associado.
- **Notificação:** novas comunicações de uma OAB também disparam o webhook do usuário.
