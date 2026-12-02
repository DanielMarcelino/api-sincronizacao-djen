-- 1. Cria a tabela "processos" se não existir
CREATE TABLE IF NOT EXISTS processos (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    numero_processo_cnj VARCHAR(20) NOT NULL UNIQUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ultima_atualizacao TIMESTAMPTZ
);

-- 2. Cria a tabela "comunicacoes" se não existir
CREATE TABLE IF NOT EXISTS comunicacoes (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fk_comunicacao_processo_id BIGINT NOT NULL,
    djen_id BIGINT NOT NULL UNIQUE,
    djen_hash VARCHAR NOT NULL,
    sigla_tribunal VARCHAR NOT NULL,
    tipo_comunicacao VARCHAR NOT NULL,
    orgao_julgador VARCHAR NOT NULL,
    meio_publicacao VARCHAR NOT NULL,
    texto TEXT NOT NULL,
    link_inteiro_teor VARCHAR,
    data_disponibilizacao TIMESTAMP NOT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_comunicacoes_processo
        FOREIGN KEY (fk_comunicacao_processo_id)
        REFERENCES processos (id)
        ON DELETE CASCADE
);

-- 3. Cria indices da tabela "comunicacoes" se não existirem
CREATE INDEX IF NOT EXISTS fk_comunicacao_processo_id_idx
    ON comunicacoes (fk_comunicacao_processo_id);

CREATE INDEX IF NOT EXISTS comunicacoes_data_disponibilizacao_idx
    ON comunicacoes (data_disponibilizacao);
