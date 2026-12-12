-- databuild migration: 001_schemas
/* 001 - Schemas da arquitetura medalhão: bronze (bruto), silver (tratado e validado), gold (dimensional). */
IF SCHEMA_ID(N'bronze') IS NULL EXEC (N'CREATE SCHEMA bronze AUTHORIZATION dbo');
GO
IF SCHEMA_ID(N'silver') IS NULL EXEC (N'CREATE SCHEMA silver AUTHORIZATION dbo');
GO
IF SCHEMA_ID(N'gold') IS NULL EXEC (N'CREATE SCHEMA gold AUTHORIZATION dbo');
GO
-- databuild migration: 002_bronze
/* 002 - Camada Bronze: dado bruto, como exportado pelo motor da Etapa 02 (scripts/export.py).
   Colunas de origem em texto (sem conversão nem validação); cada linha carrega o lote (carga_id).
   Tipagem, restrições e deduplicação acontecem na Silver. A carga em si é uma etapa futura. */

/* Lote de carga: raiz de rastreabilidade de todo dado que entra no banco. */
IF OBJECT_ID(N'bronze.carga', N'U') IS NULL
CREATE TABLE bronze.carga (
    carga_id        INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_carga PRIMARY KEY,
    origem          NVARCHAR(200)  NOT NULL,                 -- ex.: pasta/arquivo exportado pelo motor
    versao_motor    NVARCHAR(20)   NULL,
    versao_catalogo NVARCHAR(20)   NULL,
    iniciada_em     DATETIME2(0)   NOT NULL CONSTRAINT df_bronze_carga_ini DEFAULT SYSUTCDATETIME(),
    finalizada_em   DATETIME2(0)   NULL,
    status          NVARCHAR(20)   NOT NULL CONSTRAINT df_bronze_carga_status DEFAULT N'iniciada',
    observacao      NVARCHAR(500)  NULL,
    CONSTRAINT ck_bronze_carga_status CHECK (status IN (N'iniciada', N'concluida', N'falhou')),
    CONSTRAINT ck_bronze_carga_fim    CHECK (finalizada_em IS NULL OR finalizada_em >= iniciada_em)
);
GO

IF OBJECT_ID(N'bronze.obras_raw', N'U') IS NULL
CREATE TABLE bronze.obras_raw (
    bronze_id   BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_obras_raw PRIMARY KEY,
    carga_id    INT NOT NULL CONSTRAINT fk_bronze_obras_raw_carga REFERENCES bronze.carga (carga_id),
    carregado_em DATETIME2(0) NOT NULL CONSTRAINT df_bronze_obras_raw_em DEFAULT SYSUTCDATETIME(),
    obra_id     NVARCHAR(100) NULL,
    nome        NVARCHAR(500) NULL
);
GO

IF OBJECT_ID(N'bronze.medicoes_raw', N'U') IS NULL
CREATE TABLE bronze.medicoes_raw (
    bronze_id   BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_medicoes_raw PRIMARY KEY,
    carga_id    INT NOT NULL CONSTRAINT fk_bronze_medicoes_raw_carga REFERENCES bronze.carga (carga_id),
    carregado_em DATETIME2(0) NOT NULL CONSTRAINT df_bronze_medicoes_raw_em DEFAULT SYSUTCDATETIME(),
    medicao_id        NVARCHAR(100) NULL,
    obra_id           NVARCHAR(100) NULL,
    numero            NVARCHAR(50)  NULL,
    periodo_inicio    NVARCHAR(50)  NULL,
    periodo_fim       NVARCHAR(50)  NULL,
    contrato_total    NVARCHAR(50)  NULL,
    contrato_controle NVARCHAR(50)  NULL,
    arquivo_sha256    NVARCHAR(100) NULL,
    n_servicos        NVARCHAR(50)  NULL,
    n_categorias      NVARCHAR(50)  NULL
);
GO

IF OBJECT_ID(N'bronze.categorias_raw', N'U') IS NULL
CREATE TABLE bronze.categorias_raw (
    bronze_id   BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_categorias_raw PRIMARY KEY,
    carga_id    INT NOT NULL CONSTRAINT fk_bronze_categorias_raw_carga REFERENCES bronze.carga (carga_id),
    carregado_em DATETIME2(0) NOT NULL CONSTRAINT df_bronze_categorias_raw_em DEFAULT SYSUTCDATETIME(),
    medicao_id  NVARCHAR(100) NULL,
    codigo      NVARCHAR(100) NULL,
    tipo        NVARCHAR(50)  NULL,
    pai         NVARCHAR(100) NULL,
    nivel       NVARCHAR(50)  NULL,
    descricao   NVARCHAR(1000) NULL
);
GO

IF OBJECT_ID(N'bronze.servicos_raw', N'U') IS NULL
CREATE TABLE bronze.servicos_raw (
    bronze_id   BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_servicos_raw PRIMARY KEY,
    carga_id    INT NOT NULL CONSTRAINT fk_bronze_servicos_raw_carga REFERENCES bronze.carga (carga_id),
    carregado_em DATETIME2(0) NOT NULL CONSTRAINT df_bronze_servicos_raw_em DEFAULT SYSUTCDATETIME(),
    medicao_id     NVARCHAR(100) NULL,
    codigo         NVARCHAR(100) NULL,
    pai            NVARCHAR(100) NULL,
    descricao      NVARCHAR(1000) NULL,
    unidade        NVARCHAR(50)  NULL,
    codigo_servico NVARCHAR(100) NULL,
    fonte          NVARCHAR(100) NULL
);
GO

IF OBJECT_ID(N'bronze.valores_raw', N'U') IS NULL
CREATE TABLE bronze.valores_raw (
    bronze_id   BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_valores_raw PRIMARY KEY,
    carga_id    INT NOT NULL CONSTRAINT fk_bronze_valores_raw_carga REFERENCES bronze.carga (carga_id),
    carregado_em DATETIME2(0) NOT NULL CONSTRAINT df_bronze_valores_raw_em DEFAULT SYSUTCDATETIME(),
    medicao_id        NVARCHAR(100) NULL,
    codigo            NVARCHAR(100) NULL,
    tipo              NVARCHAR(50)  NULL,
    campo             NVARCHAR(50)  NULL,
    valor_armazenado  NVARCHAR(50)  NULL,
    valor_recalculado NVARCHAR(50)  NULL,
    formula           NVARCHAR(2000) NULL
);
GO

IF OBJECT_ID(N'bronze.ocorrencias_raw', N'U') IS NULL
CREATE TABLE bronze.ocorrencias_raw (
    bronze_id   BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_ocorrencias_raw PRIMARY KEY,
    carga_id    INT NOT NULL CONSTRAINT fk_bronze_ocorrencias_raw_carga REFERENCES bronze.carga (carga_id),
    carregado_em DATETIME2(0) NOT NULL CONSTRAINT df_bronze_ocorrencias_raw_em DEFAULT SYSUTCDATETIME(),
    ocorrencia_id       NVARCHAR(100) NULL,
    obra_id             NVARCHAR(100) NULL,
    medicao_id          NVARCHAR(100) NULL,
    regra               NVARCHAR(200) NULL,
    versao_regra        NVARCHAR(50)  NULL,
    classe              NVARCHAR(50)  NULL,
    severidade          NVARCHAR(50)  NULL,
    causa               NVARCHAR(50)  NULL,
    causa_raiz_id       NVARCHAR(1000) NULL,   -- ids de ocorrências primárias separados por vírgula
    aba                 NVARCHAR(200) NULL,
    celula              NVARCHAR(100) NULL,
    codigo_item         NVARCHAR(100) NULL,
    campo               NVARCHAR(100) NULL,
    descricao           NVARCHAR(2000) NULL,
    evidencia           NVARCHAR(4000) NULL,
    valor_original      NVARCHAR(50)  NULL,
    valor_esperado      NVARCHAR(50)  NULL,
    diferenca           NVARCHAR(50)  NULL,
    contabiliza_impacto NVARCHAR(50)  NULL,
    sugestao            NVARCHAR(2000) NULL
);
GO

/* Catálogo de regras exportado (catalogo.json) como documento JSON bruto. */
IF OBJECT_ID(N'bronze.catalogo_regras_raw', N'U') IS NULL
CREATE TABLE bronze.catalogo_regras_raw (
    bronze_id       BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_catalogo_regras_raw PRIMARY KEY,
    carga_id        INT NOT NULL CONSTRAINT fk_bronze_catalogo_regras_raw_carga REFERENCES bronze.carga (carga_id),
    carregado_em    DATETIME2(0) NOT NULL CONSTRAINT df_bronze_catalogo_regras_raw_em DEFAULT SYSUTCDATETIME(),
    versao_catalogo NVARCHAR(20) NULL,
    payload         NVARCHAR(MAX) NOT NULL,
    CONSTRAINT ck_bronze_catalogo_regras_raw_json CHECK (ISJSON(payload) = 1)
);
GO

/* Índices nas chaves de lote (consultas por carga e verificação de FK). */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_obras_raw_carga' AND object_id = OBJECT_ID(N'bronze.obras_raw'))
    CREATE INDEX ix_bronze_obras_raw_carga ON bronze.obras_raw (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_medicoes_raw_carga' AND object_id = OBJECT_ID(N'bronze.medicoes_raw'))
    CREATE INDEX ix_bronze_medicoes_raw_carga ON bronze.medicoes_raw (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_categorias_raw_carga' AND object_id = OBJECT_ID(N'bronze.categorias_raw'))
    CREATE INDEX ix_bronze_categorias_raw_carga ON bronze.categorias_raw (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_servicos_raw_carga' AND object_id = OBJECT_ID(N'bronze.servicos_raw'))
    CREATE INDEX ix_bronze_servicos_raw_carga ON bronze.servicos_raw (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_valores_raw_carga' AND object_id = OBJECT_ID(N'bronze.valores_raw'))
    CREATE INDEX ix_bronze_valores_raw_carga ON bronze.valores_raw (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_ocorrencias_raw_carga' AND object_id = OBJECT_ID(N'bronze.ocorrencias_raw'))
    CREATE INDEX ix_bronze_ocorrencias_raw_carga ON bronze.ocorrencias_raw (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_catalogo_regras_raw_carga' AND object_id = OBJECT_ID(N'bronze.catalogo_regras_raw'))
    CREATE INDEX ix_bronze_catalogo_regras_raw_carga ON bronze.catalogo_regras_raw (carga_id);
GO
-- databuild migration: 003_silver
/* 003 - Camada Silver: dado tipado, normalizado e validado por chaves e restrições.
   Valores financeiros em DECIMAL (nunca FLOAT): DECIMAL(18,2) para valores contábeis e
   DECIMAL(18,4) para valores armazenados/recalculados, que preservam a precisão do recálculo. */

/* ---------- obras ---------- */
IF OBJECT_ID(N'silver.obra', N'U') IS NULL
CREATE TABLE silver.obra (
    obra_id     INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_silver_obra PRIMARY KEY,
    obra_codigo NVARCHAR(40)  NOT NULL CONSTRAINT uq_silver_obra_codigo UNIQUE,   -- chave de negócio (obra_id do motor)
    nome        NVARCHAR(200) NOT NULL,
    criado_em   DATETIME2(0)  NOT NULL CONSTRAINT df_silver_obra_criado DEFAULT SYSUTCDATETIME(),
    CONSTRAINT ck_silver_obra_nome CHECK (LEN(LTRIM(RTRIM(nome))) > 0)
);
GO

/* ---------- medições ---------- */
IF OBJECT_ID(N'silver.medicao', N'U') IS NULL
CREATE TABLE silver.medicao (
    medicao_id        INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_silver_medicao PRIMARY KEY,
    obra_id           INT           NOT NULL CONSTRAINT fk_silver_medicao_obra REFERENCES silver.obra (obra_id),
    numero            SMALLINT      NOT NULL,
    rotulo            NVARCHAR(30)  NOT NULL,                 -- ex.: "MED 05"
    periodo_inicio    DATE          NULL,
    periodo_fim       DATE          NULL,
    contrato_total    DECIMAL(18,2) NOT NULL,                 -- total do contrato segundo o resumo da medição
    contrato_controle DECIMAL(18,2) NULL,                     -- contrato segundo o controle financeiro
    arquivo_sha256    CHAR(64)      NULL,                     -- rastreia o arquivo de origem
    n_servicos        INT           NOT NULL CONSTRAINT df_silver_medicao_nserv DEFAULT 0,
    n_categorias      INT           NOT NULL CONSTRAINT df_silver_medicao_ncat DEFAULT 0,
    carga_id          INT           NOT NULL CONSTRAINT fk_silver_medicao_carga REFERENCES bronze.carga (carga_id),
    CONSTRAINT uq_silver_medicao_obra_numero UNIQUE (obra_id, numero),
    CONSTRAINT uq_silver_medicao_obra_rotulo UNIQUE (obra_id, rotulo),
    CONSTRAINT uq_silver_medicao_id_obra     UNIQUE (medicao_id, obra_id),    -- alvo de FK composta (consistência obra x medição)
    CONSTRAINT ck_silver_medicao_numero  CHECK (numero > 0),
    CONSTRAINT ck_silver_medicao_periodo CHECK (periodo_inicio IS NULL OR periodo_fim IS NULL OR periodo_fim >= periodo_inicio),
    CONSTRAINT ck_silver_medicao_contrato CHECK (contrato_total >= 0 AND (contrato_controle IS NULL OR contrato_controle >= 0)),
    CONSTRAINT ck_silver_medicao_sha CHECK (arquivo_sha256 IS NULL OR arquivo_sha256 NOT LIKE '%[^0-9a-fA-F]%'),
    CONSTRAINT ck_silver_medicao_contagens CHECK (n_servicos >= 0 AND n_categorias >= 0)
);
GO

/* ---------- itens da medição: hierarquia total > lote > seção > serviço (folha) ---------- */
IF OBJECT_ID(N'silver.item_medicao', N'U') IS NULL
CREATE TABLE silver.item_medicao (
    item_id            BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_silver_item_medicao PRIMARY KEY,
    medicao_id         INT           NOT NULL CONSTRAINT fk_silver_item_medicao_medicao REFERENCES silver.medicao (medicao_id),
    codigo             NVARCHAR(40)  NOT NULL,                -- ex.: "A.1.1.5"; "TOTAL" para o total da obra
    tipo               NVARCHAR(10)  NOT NULL,                -- folha = serviço; secao/lote = categorias; total
    pai_item_id        BIGINT        NULL,
    nivel              TINYINT       NOT NULL,
    descricao          NVARCHAR(500) NULL,
    unidade            NVARCHAR(20)  NULL,                    -- só serviços
    codigo_servico_ref NVARCHAR(40)  NULL,                    -- código na tabela de preços (ex.: SINAPI), só serviços
    fonte              NVARCHAR(40)  NULL,                    -- só serviços
    CONSTRAINT uq_silver_item_medicao_codigo UNIQUE (medicao_id, codigo),
    CONSTRAINT uq_silver_item_medicao_id     UNIQUE (medicao_id, item_id),    -- alvo de FKs compostas (item pertence à medição)
    CONSTRAINT fk_silver_item_medicao_pai FOREIGN KEY (medicao_id, pai_item_id) REFERENCES silver.item_medicao (medicao_id, item_id),
    CONSTRAINT ck_silver_item_medicao_tipo  CHECK (tipo IN (N'folha', N'secao', N'lote', N'total')),
    CONSTRAINT ck_silver_item_medicao_nivel CHECK (nivel BETWEEN 0 AND 9),
    CONSTRAINT ck_silver_item_medicao_total CHECK (tipo <> N'total' OR pai_item_id IS NULL),
    CONSTRAINT ck_silver_item_medicao_servico CHECK (tipo = N'folha' OR (unidade IS NULL AND codigo_servico_ref IS NULL AND fonte IS NULL))
);
GO

/* ---------- valores por item e campo (armazenado x recálculo independente) ---------- */
IF OBJECT_ID(N'silver.valor_item', N'U') IS NULL
CREATE TABLE silver.valor_item (
    valor_id          BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_silver_valor_item PRIMARY KEY,
    item_id           BIGINT        NOT NULL CONSTRAINT fk_silver_valor_item_item REFERENCES silver.item_medicao (item_id),
    campo             NVARCHAR(20)  NOT NULL,
    valor_armazenado  DECIMAL(18,4) NULL,                     -- valor guardado na planilha
    valor_recalculado DECIMAL(18,4) NULL,                     -- esperado a partir das entradas primárias
    CONSTRAINT uq_silver_valor_item UNIQUE (item_id, campo),
    CONSTRAINT ck_silver_valor_item_campo CHECK (campo IN (N'valor_contrato', N'val_ant', N'val_med', N'val_ac', N'saldo'))
);
GO

/* ---------- fórmulas das células (somente células que têm fórmula) ---------- */
IF OBJECT_ID(N'silver.formula_item', N'U') IS NULL
CREATE TABLE silver.formula_item (
    formula_id    BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_silver_formula_item PRIMARY KEY,
    item_id       BIGINT        NOT NULL CONSTRAINT fk_silver_formula_item_item REFERENCES silver.item_medicao (item_id),
    campo         NVARCHAR(20)  NOT NULL,
    formula_texto NVARCHAR(1000) NOT NULL,
    CONSTRAINT uq_silver_formula_item UNIQUE (item_id, campo),
    CONSTRAINT ck_silver_formula_item_campo CHECK (campo IN (N'valor_contrato', N'val_ant', N'val_med', N'val_ac', N'saldo')),
    CONSTRAINT ck_silver_formula_item_texto CHECK (LEN(formula_texto) > 0)
);
GO

/* ---------- regras (catálogo versionado) ---------- */
IF OBJECT_ID(N'silver.regra', N'U') IS NULL
CREATE TABLE silver.regra (
    regra_id         NVARCHAR(80)   NOT NULL,
    versao           NVARCHAR(20)   NOT NULL,
    versao_catalogo  NVARCHAR(20)   NOT NULL,
    categoria        NVARCHAR(30)   NOT NULL,
    classe_padrao    NVARCHAR(40)   NOT NULL,
    severidade_padrao NVARCHAR(10)  NOT NULL,
    titulo           NVARCHAR(200)  NOT NULL,
    descricao        NVARCHAR(1000) NOT NULL,
    sugestao         NVARCHAR(1000) NULL,
    usa_recalculo    BIT            NOT NULL CONSTRAINT df_silver_regra_recalculo DEFAULT 0,
    ativa            BIT            NOT NULL CONSTRAINT df_silver_regra_ativa DEFAULT 1,
    CONSTRAINT pk_silver_regra PRIMARY KEY (regra_id, versao),
    CONSTRAINT ck_silver_regra_categoria CHECK (categoria IN (N'estrutura', N'formula', N'aritmetica', N'referencia', N'controle', N'entre_medicoes', N'contrato')),
    CONSTRAINT ck_silver_regra_classe CHECK (classe_padrao IN (N'comprovado', N'suspeita', N'excecao_legitima', N'depende_validacao_contratual')),
    CONSTRAINT ck_silver_regra_severidade CHECK (severidade_padrao IN (N'baixa', N'media', N'alta', N'critica'))
);
GO

/* ---------- ocorrências (inconsistências): primárias e cascatas ---------- */
IF OBJECT_ID(N'silver.ocorrencia', N'U') IS NULL
CREATE TABLE silver.ocorrencia (
    ocorrencia_id       NVARCHAR(20)  NOT NULL CONSTRAINT pk_silver_ocorrencia PRIMARY KEY,   -- id determinístico do motor ("OC-...")
    obra_id             INT           NOT NULL,
    medicao_id          INT           NOT NULL,
    regra_id            NVARCHAR(80)  NOT NULL,
    versao_regra        NVARCHAR(20)  NOT NULL,
    classe              NVARCHAR(40)  NOT NULL,
    severidade          NVARCHAR(10)  NOT NULL,
    causa               NVARCHAR(10)  NOT NULL,                -- primaria | cascata
    aba                 NVARCHAR(100) NULL,
    celula              NVARCHAR(30)  NULL,
    item_id             BIGINT        NULL,
    campo               NVARCHAR(30)  NULL,
    descricao           NVARCHAR(2000) NOT NULL,
    evidencia           NVARCHAR(4000) NULL,
    valor_original      DECIMAL(18,2) NULL,
    valor_esperado      DECIMAL(18,2) NULL,
    diferenca           DECIMAL(18,2) NULL,                    -- original - esperado
    contabiliza_impacto BIT           NOT NULL CONSTRAINT df_silver_ocorrencia_impacto DEFAULT 0,
    sugestao            NVARCHAR(2000) NULL,
    carga_id            INT           NOT NULL CONSTRAINT fk_silver_ocorrencia_carga REFERENCES bronze.carga (carga_id),
    CONSTRAINT uq_silver_ocorrencia_causa UNIQUE (ocorrencia_id, causa),     -- alvo das FKs de causa raiz
    CONSTRAINT fk_silver_ocorrencia_medicao FOREIGN KEY (medicao_id, obra_id) REFERENCES silver.medicao (medicao_id, obra_id),
    CONSTRAINT fk_silver_ocorrencia_regra   FOREIGN KEY (regra_id, versao_regra) REFERENCES silver.regra (regra_id, versao),
    CONSTRAINT fk_silver_ocorrencia_item    FOREIGN KEY (medicao_id, item_id) REFERENCES silver.item_medicao (medicao_id, item_id),
    CONSTRAINT ck_silver_ocorrencia_classe CHECK (classe IN (N'comprovado', N'suspeita', N'excecao_legitima', N'depende_validacao_contratual')),
    CONSTRAINT ck_silver_ocorrencia_severidade CHECK (severidade IN (N'baixa', N'media', N'alta', N'critica')),
    CONSTRAINT ck_silver_ocorrencia_causa CHECK (causa IN (N'primaria', N'cascata')),
    /* O mesmo dinheiro nunca é contado duas vezes: só primária carrega impacto financeiro. */
    CONSTRAINT ck_silver_ocorrencia_impacto CHECK (contabiliza_impacto = 0 OR (causa = N'primaria' AND diferenca IS NOT NULL))
);
GO

/* ---------- rastreabilidade cascata -> causa raiz primária ---------- */
IF OBJECT_ID(N'silver.ocorrencia_causa_raiz', N'U') IS NULL
CREATE TABLE silver.ocorrencia_causa_raiz (
    cascata_id     NVARCHAR(20) NOT NULL,
    primaria_id    NVARCHAR(20) NOT NULL,
    /* Colunas constantes que, com a FK composta, garantem pelo esquema que o lado "cascata"
       é cascata e o lado "primaria" é primária. */
    cascata_causa  NVARCHAR(10) NOT NULL CONSTRAINT df_silver_causa_raiz_c DEFAULT N'cascata',
    primaria_causa NVARCHAR(10) NOT NULL CONSTRAINT df_silver_causa_raiz_p DEFAULT N'primaria',
    CONSTRAINT pk_silver_ocorrencia_causa_raiz PRIMARY KEY (cascata_id, primaria_id),
    CONSTRAINT ck_silver_causa_raiz_c CHECK (cascata_causa = N'cascata'),
    CONSTRAINT ck_silver_causa_raiz_p CHECK (primaria_causa = N'primaria'),
    CONSTRAINT fk_silver_causa_raiz_cascata  FOREIGN KEY (cascata_id,  cascata_causa)  REFERENCES silver.ocorrencia (ocorrencia_id, causa),
    CONSTRAINT fk_silver_causa_raiz_primaria FOREIGN KEY (primaria_id, primaria_causa) REFERENCES silver.ocorrencia (ocorrencia_id, causa)
);
GO

/* ---------- log de processamento (rastreabilidade operacional) ---------- */
IF OBJECT_ID(N'silver.log_processamento', N'U') IS NULL
CREATE TABLE silver.log_processamento (
    log_id    BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_silver_log_processamento PRIMARY KEY,
    carga_id  INT            NOT NULL CONSTRAINT fk_silver_log_carga REFERENCES bronze.carga (carga_id),
    etapa     NVARCHAR(60)   NOT NULL,
    nivel     NVARCHAR(10)   NOT NULL CONSTRAINT df_silver_log_nivel DEFAULT N'info',
    mensagem  NVARCHAR(2000) NOT NULL,
    criado_em DATETIME2(0)   NOT NULL CONSTRAINT df_silver_log_criado DEFAULT SYSUTCDATETIME(),
    CONSTRAINT ck_silver_log_nivel CHECK (nivel IN (N'info', N'aviso', N'erro'))
);
GO

/* ---------- índices ---------- */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_silver_medicao_carga' AND object_id = OBJECT_ID(N'silver.medicao'))
    CREATE INDEX ix_silver_medicao_carga ON silver.medicao (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_silver_item_medicao_pai' AND object_id = OBJECT_ID(N'silver.item_medicao'))
    CREATE INDEX ix_silver_item_medicao_pai ON silver.item_medicao (medicao_id, pai_item_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_silver_ocorrencia_medicao_classe' AND object_id = OBJECT_ID(N'silver.ocorrencia'))
    CREATE INDEX ix_silver_ocorrencia_medicao_classe ON silver.ocorrencia (medicao_id, classe, severidade)
        INCLUDE (causa, diferenca, contabiliza_impacto);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_silver_ocorrencia_regra' AND object_id = OBJECT_ID(N'silver.ocorrencia'))
    CREATE INDEX ix_silver_ocorrencia_regra ON silver.ocorrencia (regra_id, versao_regra);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_silver_ocorrencia_item' AND object_id = OBJECT_ID(N'silver.ocorrencia'))
    CREATE INDEX ix_silver_ocorrencia_item ON silver.ocorrencia (medicao_id, item_id) WHERE item_id IS NOT NULL;
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_silver_ocorrencia_carga' AND object_id = OBJECT_ID(N'silver.ocorrencia'))
    CREATE INDEX ix_silver_ocorrencia_carga ON silver.ocorrencia (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_silver_causa_raiz_primaria' AND object_id = OBJECT_ID(N'silver.ocorrencia_causa_raiz'))
    CREATE INDEX ix_silver_causa_raiz_primaria ON silver.ocorrencia_causa_raiz (primaria_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_silver_log_carga' AND object_id = OBJECT_ID(N'silver.log_processamento'))
    CREATE INDEX ix_silver_log_carga ON silver.log_processamento (carga_id, criado_em);
GO
-- databuild migration: 004_silver_views
/* 004 - Visões da Silver: serviços, categorias, erros primários, cascatas e verificações de qualidade. */

CREATE OR ALTER VIEW silver.vw_servico AS
SELECT i.item_id, i.medicao_id, m.obra_id, m.rotulo AS medicao, i.codigo, p.codigo AS codigo_pai,
       i.descricao, i.unidade, i.codigo_servico_ref, i.fonte
FROM silver.item_medicao AS i
JOIN silver.medicao      AS m ON m.medicao_id = i.medicao_id
LEFT JOIN silver.item_medicao AS p ON p.medicao_id = i.medicao_id AND p.item_id = i.pai_item_id
WHERE i.tipo = N'folha';
GO

CREATE OR ALTER VIEW silver.vw_categoria AS
SELECT i.item_id, i.medicao_id, m.obra_id, m.rotulo AS medicao, i.codigo, i.tipo, i.nivel,
       p.codigo AS codigo_pai, i.descricao
FROM silver.item_medicao AS i
JOIN silver.medicao      AS m ON m.medicao_id = i.medicao_id
LEFT JOIN silver.item_medicao AS p ON p.medicao_id = i.medicao_id AND p.item_id = i.pai_item_id
WHERE i.tipo <> N'folha';
GO

/* Erros primários: o valor armazenado diverge do que a própria linha deveria produzir. */
CREATE OR ALTER VIEW silver.vw_erro_primario AS
SELECT o.ocorrencia_id, o.obra_id, o.medicao_id, m.rotulo AS medicao, o.regra_id, o.versao_regra,
       o.classe, o.severidade, o.aba, o.celula, o.item_id, o.campo, o.descricao,
       o.valor_original, o.valor_esperado, o.diferenca, o.contabiliza_impacto,
       (SELECT COUNT(*) FROM silver.ocorrencia_causa_raiz AS c WHERE c.primaria_id = o.ocorrencia_id) AS n_cascatas
FROM silver.ocorrencia AS o
JOIN silver.medicao    AS m ON m.medicao_id = o.medicao_id
WHERE o.causa = N'primaria';
GO

/* Cascatas: efeito herdado de erro anterior, com as causas raiz primárias. */
CREATE OR ALTER VIEW silver.vw_cascata AS
SELECT o.ocorrencia_id, o.obra_id, o.medicao_id, m.rotulo AS medicao, o.regra_id, o.versao_regra,
       o.classe, o.severidade, o.aba, o.celula, o.item_id, o.campo, o.descricao,
       o.valor_original, o.valor_esperado, o.diferenca,
       (SELECT STRING_AGG(c.primaria_id, N',') WITHIN GROUP (ORDER BY c.primaria_id)
          FROM silver.ocorrencia_causa_raiz AS c WHERE c.cascata_id = o.ocorrencia_id) AS causas_raiz
FROM silver.ocorrencia AS o
JOIN silver.medicao    AS m ON m.medicao_id = o.medicao_id
WHERE o.causa = N'cascata';
GO

/* Verificações de qualidade: devem devolver 0 linhas em um banco consistente. */
CREATE OR ALTER VIEW silver.vw_qualidade_cascata_sem_causa AS
SELECT o.ocorrencia_id
FROM silver.ocorrencia AS o
WHERE o.causa = N'cascata'
  AND NOT EXISTS (SELECT 1 FROM silver.ocorrencia_causa_raiz AS c WHERE c.cascata_id = o.ocorrencia_id);
GO

CREATE OR ALTER VIEW silver.vw_qualidade_impacto_duplicado AS
SELECT o.medicao_id, o.aba, o.celula, COUNT(*) AS n
FROM silver.ocorrencia AS o
WHERE o.contabiliza_impacto = 1
GROUP BY o.medicao_id, o.aba, o.celula
HAVING COUNT(*) > 1;
GO
-- databuild migration: 005_gold
/* 005 - Camada Gold: modelo dimensional (Star Schema) para consumo direto pelo Power BI.
   Dimensões: data, obra, medição, item, regra, classe, severidade, causa.
   Fatos: fact_valor_item (medição x item), fact_medicao (por medição), fact_ocorrencia (por ocorrência).
   Ponte: bridge_cascata_primaria (cascata -> causa raiz primária).
   As chaves substitutas (_key) são geradas aqui; o id de origem fica em *_origem para a carga idempotente.
   Membro "não informado": chave -1 nas dimensões (0 em dim_data), criado em 006_gold_seed.sql. */

/* ---------- dimensões ---------- */
IF OBJECT_ID(N'gold.dim_data', N'U') IS NULL
CREATE TABLE gold.dim_data (
    data_key        INT           NOT NULL CONSTRAINT pk_gold_dim_data PRIMARY KEY,     -- AAAAMMDD; 0 = não informado
    data            DATE          NOT NULL CONSTRAINT uq_gold_dim_data_data UNIQUE,
    ano             SMALLINT      NOT NULL,
    trimestre       TINYINT       NOT NULL,
    mes             TINYINT       NOT NULL,
    nome_mes        NVARCHAR(20)  NOT NULL,
    ano_mes         CHAR(7)       NOT NULL,                                              -- AAAA-MM
    dia             TINYINT       NOT NULL,
    dia_semana      TINYINT       NOT NULL,                                              -- 1 = segunda ... 7 = domingo
    nome_dia_semana NVARCHAR(20)  NOT NULL
);
GO

IF OBJECT_ID(N'gold.dim_obra', N'U') IS NULL
CREATE TABLE gold.dim_obra (
    obra_key       INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_gold_dim_obra PRIMARY KEY,
    obra_id_origem INT           NULL CONSTRAINT uq_gold_dim_obra_origem UNIQUE,          -- silver.obra.obra_id
    obra_codigo    NVARCHAR(40)  NOT NULL,
    nome           NVARCHAR(200) NOT NULL
);
GO

IF OBJECT_ID(N'gold.dim_medicao', N'U') IS NULL
CREATE TABLE gold.dim_medicao (
    medicao_key        INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_gold_dim_medicao PRIMARY KEY,
    medicao_id_origem  INT          NULL CONSTRAINT uq_gold_dim_medicao_origem UNIQUE,   -- silver.medicao.medicao_id
    obra_key           INT          NOT NULL CONSTRAINT fk_gold_dim_medicao_obra REFERENCES gold.dim_obra (obra_key),
    numero             SMALLINT     NOT NULL,
    rotulo             NVARCHAR(30) NOT NULL,
    periodo_inicio_key INT          NOT NULL CONSTRAINT fk_gold_dim_medicao_ini REFERENCES gold.dim_data (data_key),
    periodo_fim_key    INT          NOT NULL CONSTRAINT fk_gold_dim_medicao_fim REFERENCES gold.dim_data (data_key),
    arquivo_sha256     CHAR(64)     NULL
);
GO

IF OBJECT_ID(N'gold.dim_item', N'U') IS NULL
CREATE TABLE gold.dim_item (
    item_key           INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_gold_dim_item PRIMARY KEY,
    obra_key           INT           NOT NULL CONSTRAINT fk_gold_dim_item_obra REFERENCES gold.dim_obra (obra_key),
    codigo             NVARCHAR(40)  NOT NULL,
    tipo               NVARCHAR(14)  NOT NULL,                     -- folha | secao | lote | total | nao_informado
    nivel              TINYINT       NOT NULL,
    descricao          NVARCHAR(500) NULL,                         -- Tipo 1: vale a descrição da medição mais recente
    unidade            NVARCHAR(20)  NULL,
    codigo_servico_ref NVARCHAR(40)  NULL,
    codigo_pai         NVARCHAR(40)  NULL,
    descricao_pai      NVARCHAR(500) NULL,
    CONSTRAINT uq_gold_dim_item UNIQUE (obra_key, codigo)
);
GO

IF OBJECT_ID(N'gold.dim_regra', N'U') IS NULL
CREATE TABLE gold.dim_regra (
    regra_key         INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_gold_dim_regra PRIMARY KEY,
    regra_id          NVARCHAR(80)  NOT NULL,
    versao            NVARCHAR(20)  NOT NULL,
    categoria         NVARCHAR(30)  NOT NULL,
    titulo            NVARCHAR(200) NOT NULL,
    classe_padrao     NVARCHAR(40)  NOT NULL,
    severidade_padrao NVARCHAR(10)  NOT NULL,
    usa_recalculo     BIT           NOT NULL,
    CONSTRAINT uq_gold_dim_regra UNIQUE (regra_id, versao)
);
GO

IF OBJECT_ID(N'gold.dim_classe', N'U') IS NULL
CREATE TABLE gold.dim_classe (
    classe_key TINYINT       NOT NULL CONSTRAINT pk_gold_dim_classe PRIMARY KEY,
    classe     NVARCHAR(40)  NOT NULL CONSTRAINT uq_gold_dim_classe UNIQUE,
    rotulo     NVARCHAR(80)  NOT NULL,
    ordem      TINYINT       NOT NULL
);
GO

IF OBJECT_ID(N'gold.dim_severidade', N'U') IS NULL
CREATE TABLE gold.dim_severidade (
    severidade_key TINYINT      NOT NULL CONSTRAINT pk_gold_dim_severidade PRIMARY KEY,
    severidade     NVARCHAR(10) NOT NULL CONSTRAINT uq_gold_dim_severidade UNIQUE,
    rotulo         NVARCHAR(40) NOT NULL,
    ordem          TINYINT      NOT NULL                           -- 1 = menos grave; usar para ordenar no Power BI
);
GO

IF OBJECT_ID(N'gold.dim_causa', N'U') IS NULL
CREATE TABLE gold.dim_causa (
    causa_key TINYINT      NOT NULL CONSTRAINT pk_gold_dim_causa PRIMARY KEY,
    causa     NVARCHAR(10) NOT NULL CONSTRAINT uq_gold_dim_causa UNIQUE,
    rotulo    NVARCHAR(40) NOT NULL
);
GO

/* ---------- fatos ---------- */
/* Grão: uma linha por medição x item. Valores armazenados e recalculados lado a lado. */
IF OBJECT_ID(N'gold.fact_valor_item', N'U') IS NULL
CREATE TABLE gold.fact_valor_item (
    medicao_key INT NOT NULL CONSTRAINT fk_gold_fact_valor_item_medicao REFERENCES gold.dim_medicao (medicao_key),
    item_key    INT NOT NULL CONSTRAINT fk_gold_fact_valor_item_item    REFERENCES gold.dim_item (item_key),
    valor_contrato        DECIMAL(18,4) NULL,
    val_ant               DECIMAL(18,4) NULL,
    val_med               DECIMAL(18,4) NULL,
    val_ac                DECIMAL(18,4) NULL,
    saldo                 DECIMAL(18,4) NULL,
    valor_contrato_recalc DECIMAL(18,4) NULL,
    val_ant_recalc        DECIMAL(18,4) NULL,
    val_med_recalc        DECIMAL(18,4) NULL,
    val_ac_recalc         DECIMAL(18,4) NULL,
    saldo_recalc          DECIMAL(18,4) NULL,
    CONSTRAINT pk_gold_fact_valor_item PRIMARY KEY (medicao_key, item_key)
);
GO

/* Grão: uma linha por medição (indicadores do total da obra). */
IF OBJECT_ID(N'gold.fact_medicao', N'U') IS NULL
CREATE TABLE gold.fact_medicao (
    medicao_key       INT NOT NULL CONSTRAINT pk_gold_fact_medicao PRIMARY KEY
                          CONSTRAINT fk_gold_fact_medicao_medicao REFERENCES gold.dim_medicao (medicao_key),
    obra_key          INT NOT NULL CONSTRAINT fk_gold_fact_medicao_obra REFERENCES gold.dim_obra (obra_key),
    data_key          INT NOT NULL CONSTRAINT fk_gold_fact_medicao_data REFERENCES gold.dim_data (data_key),
    contrato_total    DECIMAL(18,2) NOT NULL,
    contrato_controle DECIMAL(18,2) NULL,
    valor_medido_mes  DECIMAL(18,4) NULL,
    valor_acumulado   DECIMAL(18,4) NULL,
    saldo             DECIMAL(18,4) NULL,
    n_servicos        INT NOT NULL,
    n_categorias      INT NOT NULL
);
GO

/* Grão: uma linha por ocorrência. impacto_contabilizado soma só primárias (nunca conta o mesmo dinheiro duas vezes). */
IF OBJECT_ID(N'gold.fact_ocorrencia', N'U') IS NULL
CREATE TABLE gold.fact_ocorrencia (
    ocorrencia_key       BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_gold_fact_ocorrencia PRIMARY KEY,
    ocorrencia_id        NVARCHAR(20)  NOT NULL CONSTRAINT uq_gold_fact_ocorrencia_id UNIQUE,   -- chave degenerada (rastreia a Silver)
    obra_key             INT     NOT NULL CONSTRAINT fk_gold_fact_ocorrencia_obra REFERENCES gold.dim_obra (obra_key),
    medicao_key          INT     NOT NULL CONSTRAINT fk_gold_fact_ocorrencia_medicao REFERENCES gold.dim_medicao (medicao_key),
    item_key             INT     NOT NULL CONSTRAINT fk_gold_fact_ocorrencia_item REFERENCES gold.dim_item (item_key),
    regra_key            INT     NOT NULL CONSTRAINT fk_gold_fact_ocorrencia_regra REFERENCES gold.dim_regra (regra_key),
    classe_key           TINYINT NOT NULL CONSTRAINT fk_gold_fact_ocorrencia_classe REFERENCES gold.dim_classe (classe_key),
    severidade_key       TINYINT NOT NULL CONSTRAINT fk_gold_fact_ocorrencia_sev REFERENCES gold.dim_severidade (severidade_key),
    causa_key            TINYINT NOT NULL CONSTRAINT fk_gold_fact_ocorrencia_causa REFERENCES gold.dim_causa (causa_key),
    data_key             INT     NOT NULL CONSTRAINT fk_gold_fact_ocorrencia_data REFERENCES gold.dim_data (data_key),
    aba                  NVARCHAR(100) NULL,
    celula               NVARCHAR(30)  NULL,
    campo                NVARCHAR(30)  NULL,
    qtd_ocorrencia       TINYINT       NOT NULL CONSTRAINT df_gold_fact_ocorrencia_qtd DEFAULT 1,
    valor_original       DECIMAL(18,2) NULL,
    valor_esperado       DECIMAL(18,2) NULL,
    diferenca            DECIMAL(18,2) NULL,
    contabiliza_impacto  BIT           NOT NULL,
    impacto_contabilizado DECIMAL(18,2) NOT NULL CONSTRAINT df_gold_fact_ocorrencia_imp DEFAULT 0,
    CONSTRAINT ck_gold_fact_ocorrencia_qtd CHECK (qtd_ocorrencia = 1),
    CONSTRAINT ck_gold_fact_ocorrencia_imp CHECK (
        (contabiliza_impacto = 1 AND impacto_contabilizado = ISNULL(diferenca, 0)) OR
        (contabiliza_impacto = 0 AND impacto_contabilizado = 0))
);
GO

IF OBJECT_ID(N'gold.bridge_cascata_primaria', N'U') IS NULL
CREATE TABLE gold.bridge_cascata_primaria (
    cascata_key  BIGINT NOT NULL CONSTRAINT fk_gold_bridge_cascata  REFERENCES gold.fact_ocorrencia (ocorrencia_key),
    primaria_key BIGINT NOT NULL CONSTRAINT fk_gold_bridge_primaria REFERENCES gold.fact_ocorrencia (ocorrencia_key),
    CONSTRAINT pk_gold_bridge_cascata_primaria PRIMARY KEY (cascata_key, primaria_key),
    CONSTRAINT ck_gold_bridge_distintas CHECK (cascata_key <> primaria_key)
);
GO

/* ---------- índices nas chaves estrangeiras dos fatos (filtro e junção do Power BI) ---------- */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_valor_item_item' AND object_id = OBJECT_ID(N'gold.fact_valor_item'))
    CREATE INDEX ix_gold_fact_valor_item_item ON gold.fact_valor_item (item_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_medicao_obra' AND object_id = OBJECT_ID(N'gold.fact_medicao'))
    CREATE INDEX ix_gold_fact_medicao_obra ON gold.fact_medicao (obra_key, data_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_ocorrencia_medicao' AND object_id = OBJECT_ID(N'gold.fact_ocorrencia'))
    CREATE INDEX ix_gold_fact_ocorrencia_medicao ON gold.fact_ocorrencia (medicao_key, classe_key, severidade_key)
        INCLUDE (causa_key, diferenca, impacto_contabilizado);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_ocorrencia_item' AND object_id = OBJECT_ID(N'gold.fact_ocorrencia'))
    CREATE INDEX ix_gold_fact_ocorrencia_item ON gold.fact_ocorrencia (item_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_ocorrencia_regra' AND object_id = OBJECT_ID(N'gold.fact_ocorrencia'))
    CREATE INDEX ix_gold_fact_ocorrencia_regra ON gold.fact_ocorrencia (regra_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_ocorrencia_obra_data' AND object_id = OBJECT_ID(N'gold.fact_ocorrencia'))
    CREATE INDEX ix_gold_fact_ocorrencia_obra_data ON gold.fact_ocorrencia (obra_key, data_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_bridge_primaria' AND object_id = OBJECT_ID(N'gold.bridge_cascata_primaria'))
    CREATE INDEX ix_gold_bridge_primaria ON gold.bridge_cascata_primaria (primaria_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_dim_medicao_obra' AND object_id = OBJECT_ID(N'gold.dim_medicao'))
    CREATE INDEX ix_gold_dim_medicao_obra ON gold.dim_medicao (obra_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_dim_medicao_periodo_inicio' AND object_id = OBJECT_ID(N'gold.dim_medicao'))
    CREATE INDEX ix_gold_dim_medicao_periodo_inicio ON gold.dim_medicao (periodo_inicio_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_dim_medicao_periodo_fim' AND object_id = OBJECT_ID(N'gold.dim_medicao'))
    CREATE INDEX ix_gold_dim_medicao_periodo_fim ON gold.dim_medicao (periodo_fim_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_medicao_data' AND object_id = OBJECT_ID(N'gold.fact_medicao'))
    CREATE INDEX ix_gold_fact_medicao_data ON gold.fact_medicao (data_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_ocorrencia_classe' AND object_id = OBJECT_ID(N'gold.fact_ocorrencia'))
    CREATE INDEX ix_gold_fact_ocorrencia_classe ON gold.fact_ocorrencia (classe_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_ocorrencia_severidade' AND object_id = OBJECT_ID(N'gold.fact_ocorrencia'))
    CREATE INDEX ix_gold_fact_ocorrencia_severidade ON gold.fact_ocorrencia (severidade_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_ocorrencia_causa' AND object_id = OBJECT_ID(N'gold.fact_ocorrencia'))
    CREATE INDEX ix_gold_fact_ocorrencia_causa ON gold.fact_ocorrencia (causa_key);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_gold_fact_ocorrencia_data' AND object_id = OBJECT_ID(N'gold.fact_ocorrencia'))
    CREATE INDEX ix_gold_fact_ocorrencia_data ON gold.fact_ocorrencia (data_key);
GO
-- databuild migration: 006_gold_seed
/* 006 - Dados de referência da Gold (não são dados da empresa): calendário, dimensões fixas e membros "não informado".
   Idempotente: só insere o que falta. */

/* Membro "não informado" do calendário (chave 0). */
IF NOT EXISTS (SELECT 1 FROM gold.dim_data WHERE data_key = 0)
    INSERT gold.dim_data (data_key, data, ano, trimestre, mes, nome_mes, ano_mes, dia, dia_semana, nome_dia_semana)
    VALUES (0, '19000101', 1900, 1, 1, N'não informado', '1900-01', 1, 1, N'não informado');
GO

/* Calendário 2020-01-01 a 2035-12-31. dia_semana não depende de SET DATEFIRST: 1900-01-01 foi segunda-feira. */
;WITH dias AS (
    SELECT CAST('20200101' AS DATE) AS d
    UNION ALL
    SELECT DATEADD(DAY, 1, d) FROM dias WHERE d < '20351231'
)
INSERT gold.dim_data (data_key, data, ano, trimestre, mes, nome_mes, ano_mes, dia, dia_semana, nome_dia_semana)
SELECT YEAR(d) * 10000 + MONTH(d) * 100 + DAY(d), d, YEAR(d), DATEPART(QUARTER, d), MONTH(d),
       CHOOSE(MONTH(d), N'janeiro', N'fevereiro', N'março', N'abril', N'maio', N'junho', N'julho',
                        N'agosto', N'setembro', N'outubro', N'novembro', N'dezembro'),
       CONVERT(CHAR(7), d, 126),
       DAY(d),
       DATEDIFF(DAY, '19000101', d) % 7 + 1,
       CHOOSE(DATEDIFF(DAY, '19000101', d) % 7 + 1, N'segunda-feira', N'terça-feira', N'quarta-feira',
                        N'quinta-feira', N'sexta-feira', N'sábado', N'domingo')
FROM dias
WHERE NOT EXISTS (SELECT 1 FROM gold.dim_data AS x WHERE x.data = dias.d)
OPTION (MAXRECURSION 0);
GO

/* Membros "não informado" de obra e item (chave -1), para fatos sem item associado. */
IF NOT EXISTS (SELECT 1 FROM gold.dim_obra WHERE obra_key = -1)
BEGIN
    SET IDENTITY_INSERT gold.dim_obra ON;
    INSERT gold.dim_obra (obra_key, obra_id_origem, obra_codigo, nome) VALUES (-1, NULL, N'nao_informado', N'Não informado');
    SET IDENTITY_INSERT gold.dim_obra OFF;
END;
GO

IF NOT EXISTS (SELECT 1 FROM gold.dim_item WHERE item_key = -1)
BEGIN
    SET IDENTITY_INSERT gold.dim_item ON;
    INSERT gold.dim_item (item_key, obra_key, codigo, tipo, nivel, descricao)
    VALUES (-1, -1, N'nao_informado', N'nao_informado', 0, N'Ocorrência sem item associado');
    SET IDENTITY_INSERT gold.dim_item OFF;
END;
GO

/* Dimensões fixas (ordem de leitura de baixo para cima na gravidade). */
INSERT gold.dim_classe (classe_key, classe, rotulo, ordem)
SELECT v.k, v.c, v.r, v.o
FROM (VALUES (1, N'comprovado',                  N'Erro comprovado',                 1),
             (2, N'suspeita',                    N'Suspeita',                        2),
             (3, N'depende_validacao_contratual', N'Depende de validação contratual', 3),
             (4, N'excecao_legitima',            N'Exceção legítima',                4)) AS v (k, c, r, o)
WHERE NOT EXISTS (SELECT 1 FROM gold.dim_classe AS x WHERE x.classe_key = v.k);
GO

INSERT gold.dim_severidade (severidade_key, severidade, rotulo, ordem)
SELECT v.k, v.s, v.r, v.o
FROM (VALUES (1, N'baixa',   N'Baixa',   1),
             (2, N'media',   N'Média',   2),
             (3, N'alta',    N'Alta',    3),
             (4, N'critica', N'Crítica', 4)) AS v (k, s, r, o)
WHERE NOT EXISTS (SELECT 1 FROM gold.dim_severidade AS x WHERE x.severidade_key = v.k);
GO

INSERT gold.dim_causa (causa_key, causa, rotulo)
SELECT v.k, v.c, v.r
FROM (VALUES (1, N'primaria', N'Erro primário'),
             (2, N'cascata',  N'Cascata (efeito herdado)')) AS v (k, c, r)
WHERE NOT EXISTS (SELECT 1 FROM gold.dim_causa AS x WHERE x.causa_key = v.k);
GO
-- databuild migration: 007_gold_load_procedure
/* 007 - Carga Silver -> Gold. Idempotente: atualiza dimensões, recarrega os fatos por inteiro, numa transação.
   Dimensões nunca são apagadas (preservam histórico); fatos são derivados e recalculados a cada execução.
   Quem chama precisa de SELECT na Silver e INSERT/UPDATE/DELETE na Gold (papel do pipeline). */
CREATE OR ALTER PROCEDURE gold.usp_carregar_gold
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRANSACTION;

    /* ---- fatos: limpar na ordem inversa das dependências ---- */
    DELETE FROM gold.bridge_cascata_primaria;
    DELETE FROM gold.fact_ocorrencia;
    DELETE FROM gold.fact_valor_item;
    DELETE FROM gold.fact_medicao;

    /* ---- dim_obra ---- */
    UPDATE d SET obra_codigo = s.obra_codigo, nome = s.nome
    FROM gold.dim_obra AS d
    JOIN silver.obra   AS s ON s.obra_id = d.obra_id_origem
    WHERE d.obra_codigo <> s.obra_codigo OR d.nome <> s.nome;

    INSERT gold.dim_obra (obra_id_origem, obra_codigo, nome)
    SELECT s.obra_id, s.obra_codigo, s.nome
    FROM silver.obra AS s
    WHERE NOT EXISTS (SELECT 1 FROM gold.dim_obra AS d WHERE d.obra_id_origem = s.obra_id);

    /* ---- dim_medicao ---- */
    UPDATE d SET numero = m.numero, rotulo = m.rotulo, arquivo_sha256 = m.arquivo_sha256,
                 periodo_inicio_key = ISNULL(YEAR(m.periodo_inicio) * 10000 + MONTH(m.periodo_inicio) * 100 + DAY(m.periodo_inicio), 0),
                 periodo_fim_key    = ISNULL(YEAR(m.periodo_fim)    * 10000 + MONTH(m.periodo_fim)    * 100 + DAY(m.periodo_fim), 0)
    FROM gold.dim_medicao AS d
    JOIN silver.medicao   AS m ON m.medicao_id = d.medicao_id_origem;

    INSERT gold.dim_medicao (medicao_id_origem, obra_key, numero, rotulo, periodo_inicio_key, periodo_fim_key, arquivo_sha256)
    SELECT m.medicao_id, o.obra_key, m.numero, m.rotulo,
           ISNULL(YEAR(m.periodo_inicio) * 10000 + MONTH(m.periodo_inicio) * 100 + DAY(m.periodo_inicio), 0),
           ISNULL(YEAR(m.periodo_fim)    * 10000 + MONTH(m.periodo_fim)    * 100 + DAY(m.periodo_fim), 0),
           m.arquivo_sha256
    FROM silver.medicao AS m
    JOIN gold.dim_obra  AS o ON o.obra_id_origem = m.obra_id
    WHERE NOT EXISTS (SELECT 1 FROM gold.dim_medicao AS d WHERE d.medicao_id_origem = m.medicao_id);

    /* ---- dim_item (Tipo 1: atributos da medição mais recente em que o item aparece) ---- */
    ;WITH base AS (
        SELECT m.obra_id, i.codigo, i.tipo, i.nivel, i.descricao, i.unidade, i.codigo_servico_ref,
               p.codigo AS codigo_pai, p.descricao AS descricao_pai,
               ROW_NUMBER() OVER (PARTITION BY m.obra_id, i.codigo ORDER BY m.numero DESC) AS rn
        FROM silver.item_medicao AS i
        JOIN silver.medicao      AS m ON m.medicao_id = i.medicao_id
        LEFT JOIN silver.item_medicao AS p ON p.medicao_id = i.medicao_id AND p.item_id = i.pai_item_id
    ), src AS (
        SELECT o.obra_key, b.* FROM base AS b JOIN gold.dim_obra AS o ON o.obra_id_origem = b.obra_id WHERE b.rn = 1
    )
    UPDATE d SET tipo = s.tipo, nivel = s.nivel, descricao = s.descricao, unidade = s.unidade,
                 codigo_servico_ref = s.codigo_servico_ref, codigo_pai = s.codigo_pai, descricao_pai = s.descricao_pai
    FROM gold.dim_item AS d
    JOIN src AS s ON s.obra_key = d.obra_key AND s.codigo = d.codigo
    WHERE d.item_key > 0;

    ;WITH base AS (
        SELECT m.obra_id, i.codigo, i.tipo, i.nivel, i.descricao, i.unidade, i.codigo_servico_ref,
               p.codigo AS codigo_pai, p.descricao AS descricao_pai,
               ROW_NUMBER() OVER (PARTITION BY m.obra_id, i.codigo ORDER BY m.numero DESC) AS rn
        FROM silver.item_medicao AS i
        JOIN silver.medicao      AS m ON m.medicao_id = i.medicao_id
        LEFT JOIN silver.item_medicao AS p ON p.medicao_id = i.medicao_id AND p.item_id = i.pai_item_id
    )
    INSERT gold.dim_item (obra_key, codigo, tipo, nivel, descricao, unidade, codigo_servico_ref, codigo_pai, descricao_pai)
    SELECT o.obra_key, b.codigo, b.tipo, b.nivel, b.descricao, b.unidade, b.codigo_servico_ref, b.codigo_pai, b.descricao_pai
    FROM base AS b
    JOIN gold.dim_obra AS o ON o.obra_id_origem = b.obra_id
    WHERE b.rn = 1
      AND NOT EXISTS (SELECT 1 FROM gold.dim_item AS d WHERE d.obra_key = o.obra_key AND d.codigo = b.codigo);

    /* ---- dim_regra ---- */
    UPDATE d SET categoria = r.categoria, titulo = r.titulo, classe_padrao = r.classe_padrao,
                 severidade_padrao = r.severidade_padrao, usa_recalculo = r.usa_recalculo
    FROM gold.dim_regra AS d
    JOIN silver.regra   AS r ON r.regra_id = d.regra_id AND r.versao = d.versao;

    INSERT gold.dim_regra (regra_id, versao, categoria, titulo, classe_padrao, severidade_padrao, usa_recalculo)
    SELECT r.regra_id, r.versao, r.categoria, r.titulo, r.classe_padrao, r.severidade_padrao, r.usa_recalculo
    FROM silver.regra AS r
    WHERE NOT EXISTS (SELECT 1 FROM gold.dim_regra AS d WHERE d.regra_id = r.regra_id AND d.versao = r.versao);

    /* ---- fact_medicao ---- */
    INSERT gold.fact_medicao (medicao_key, obra_key, data_key, contrato_total, contrato_controle,
                              valor_medido_mes, valor_acumulado, saldo, n_servicos, n_categorias)
    SELECT dm.medicao_key, dm.obra_key, dm.periodo_fim_key, m.contrato_total, m.contrato_controle,
           MAX(CASE WHEN v.campo = N'val_med' THEN v.valor_armazenado END),
           MAX(CASE WHEN v.campo = N'val_ac'  THEN v.valor_armazenado END),
           MAX(CASE WHEN v.campo = N'saldo'   THEN v.valor_armazenado END),
           m.n_servicos, m.n_categorias
    FROM silver.medicao AS m
    JOIN gold.dim_medicao AS dm ON dm.medicao_id_origem = m.medicao_id
    LEFT JOIN silver.item_medicao AS i ON i.medicao_id = m.medicao_id AND i.tipo = N'total'
    LEFT JOIN silver.valor_item   AS v ON v.item_id = i.item_id
    GROUP BY dm.medicao_key, dm.obra_key, dm.periodo_fim_key, m.contrato_total, m.contrato_controle, m.n_servicos, m.n_categorias;

    /* ---- fact_valor_item ---- */
    INSERT gold.fact_valor_item (medicao_key, item_key, valor_contrato, val_ant, val_med, val_ac, saldo,
                                 valor_contrato_recalc, val_ant_recalc, val_med_recalc, val_ac_recalc, saldo_recalc)
    SELECT dm.medicao_key, di.item_key,
           MAX(CASE WHEN v.campo = N'valor_contrato' THEN v.valor_armazenado END),
           MAX(CASE WHEN v.campo = N'val_ant'        THEN v.valor_armazenado END),
           MAX(CASE WHEN v.campo = N'val_med'        THEN v.valor_armazenado END),
           MAX(CASE WHEN v.campo = N'val_ac'         THEN v.valor_armazenado END),
           MAX(CASE WHEN v.campo = N'saldo'          THEN v.valor_armazenado END),
           MAX(CASE WHEN v.campo = N'valor_contrato' THEN v.valor_recalculado END),
           MAX(CASE WHEN v.campo = N'val_ant'        THEN v.valor_recalculado END),
           MAX(CASE WHEN v.campo = N'val_med'        THEN v.valor_recalculado END),
           MAX(CASE WHEN v.campo = N'val_ac'         THEN v.valor_recalculado END),
           MAX(CASE WHEN v.campo = N'saldo'          THEN v.valor_recalculado END)
    FROM silver.valor_item AS v
    JOIN silver.item_medicao AS i  ON i.item_id = v.item_id
    JOIN silver.medicao      AS m  ON m.medicao_id = i.medicao_id
    JOIN gold.dim_medicao    AS dm ON dm.medicao_id_origem = m.medicao_id
    JOIN gold.dim_item       AS di ON di.obra_key = dm.obra_key AND di.codigo = i.codigo
    GROUP BY dm.medicao_key, di.item_key;

    /* ---- fact_ocorrencia ---- */
    INSERT gold.fact_ocorrencia (ocorrencia_id, obra_key, medicao_key, item_key, regra_key, classe_key, severidade_key,
                                 causa_key, data_key, aba, celula, campo, valor_original, valor_esperado, diferenca,
                                 contabiliza_impacto, impacto_contabilizado)
    SELECT o.ocorrencia_id, dm.obra_key, dm.medicao_key, ISNULL(di.item_key, -1), dr.regra_key,
           dc.classe_key, ds.severidade_key, dca.causa_key, dm.periodo_fim_key, o.aba, o.celula, o.campo,
           o.valor_original, o.valor_esperado, o.diferenca, o.contabiliza_impacto,
           CASE WHEN o.contabiliza_impacto = 1 THEN ISNULL(o.diferenca, 0) ELSE 0 END
    FROM silver.ocorrencia AS o
    JOIN gold.dim_medicao  AS dm  ON dm.medicao_id_origem = o.medicao_id
    JOIN gold.dim_regra    AS dr  ON dr.regra_id = o.regra_id AND dr.versao = o.versao_regra
    JOIN gold.dim_classe   AS dc  ON dc.classe = o.classe
    JOIN gold.dim_severidade AS ds ON ds.severidade = o.severidade
    JOIN gold.dim_causa    AS dca ON dca.causa = o.causa
    LEFT JOIN silver.item_medicao AS i  ON i.item_id = o.item_id
    LEFT JOIN gold.dim_item       AS di ON di.obra_key = dm.obra_key AND di.codigo = i.codigo;

    /* ---- ponte cascata -> primária ---- */
    INSERT gold.bridge_cascata_primaria (cascata_key, primaria_key)
    SELECT fc.ocorrencia_key, fp.ocorrencia_key
    FROM silver.ocorrencia_causa_raiz AS c
    JOIN gold.fact_ocorrencia AS fc ON fc.ocorrencia_id = c.cascata_id
    JOIN gold.fact_ocorrencia AS fp ON fp.ocorrencia_id = c.primaria_id;

    COMMIT TRANSACTION;
END;
GO
-- databuild migration: 008_security
/* 008 - Papéis e permissões (sem logins e sem senhas; os logins são criados por `dbadmin.py provision`
   a partir de variáveis de ambiente).
   rl_databuild_pipeline     : processamento do pipeline (lê e grava bronze, silver e gold, executa procedimentos).
   rl_databuild_powerbi_reader: somente leitura da Gold; acesso negado explicitamente a bronze e silver. */
IF DATABASE_PRINCIPAL_ID(N'rl_databuild_pipeline') IS NULL CREATE ROLE rl_databuild_pipeline AUTHORIZATION dbo;
GO
IF DATABASE_PRINCIPAL_ID(N'rl_databuild_powerbi_reader') IS NULL CREATE ROLE rl_databuild_powerbi_reader AUTHORIZATION dbo;
GO

GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::bronze TO rl_databuild_pipeline;
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::silver TO rl_databuild_pipeline;
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::gold   TO rl_databuild_pipeline;
GO

GRANT SELECT ON SCHEMA::gold TO rl_databuild_powerbi_reader;
DENY  SELECT, INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::bronze TO rl_databuild_powerbi_reader;
DENY  SELECT, INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::silver TO rl_databuild_powerbi_reader;
DENY  INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::gold TO rl_databuild_powerbi_reader;
GO
-- databuild migration: 009_bronze_ingestao
/* 009 - Bronze: rastreabilidade da ingestão (Etapa 04).
   A 002 guarda a exportação estruturada; esta migration acrescenta o que a ingestão exige e a 002 não tinha:
     bronze.arquivo        identidade do arquivo por SHA-256 (um arquivo de conteúdo idêntico entra uma única vez)
     bronze.aba            abas de cada arquivo, com contagens e hash de conteúdo
     bronze.celula_raw     cada célula preenchida: arquivo, aba, linha, coluna, célula, fórmula e valor armazenado
     bronze.carga_arquivo  o que aconteceu com cada arquivo em cada execução (carregado, duplicado, falhou)
     bronze.carga_log      log de processamento por execução
   E liga as tabelas estruturadas existentes ao arquivo e à posição de origem (arquivo_id, linha/célula).
   Nenhum dado é corrigido nem convertido: valores ficam em texto, como o Excel os guardou. */

IF OBJECT_ID(N'bronze.arquivo', N'U') IS NULL
CREATE TABLE bronze.arquivo (
    arquivo_id         INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_arquivo PRIMARY KEY,
    sha256             CHAR(64)      NOT NULL CONSTRAINT uq_bronze_arquivo_sha256 UNIQUE,
    nome_arquivo       NVARCHAR(260) NOT NULL,
    tamanho_bytes      BIGINT        NOT NULL,
    modificado_origem  DATETIME2(0)  NULL,
    medicao_id         NVARCHAR(100) NULL,           -- rótulo derivado do nome (ex.: MED 03)
    n_abas             INT           NOT NULL,
    n_celulas          INT           NOT NULL,       -- células preenchidas
    n_formulas         INT           NOT NULL,
    n_erros            INT           NOT NULL,
    primeira_carga_id  INT           NOT NULL CONSTRAINT fk_bronze_arquivo_carga REFERENCES bronze.carga (carga_id),
    registrado_em      DATETIME2(0)  NOT NULL CONSTRAINT df_bronze_arquivo_em DEFAULT SYSUTCDATETIME(),
    CONSTRAINT ck_bronze_arquivo_sha CHECK (sha256 NOT LIKE '%[^0-9a-f]%'),
    CONSTRAINT ck_bronze_arquivo_cont CHECK (n_abas >= 0 AND n_celulas >= 0 AND n_formulas >= 0 AND n_erros >= 0)
);
GO

IF OBJECT_ID(N'bronze.aba', N'U') IS NULL
CREATE TABLE bronze.aba (
    aba_id          INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_aba PRIMARY KEY,
    arquivo_id      INT           NOT NULL CONSTRAINT fk_bronze_aba_arquivo REFERENCES bronze.arquivo (arquivo_id),
    indice          INT           NOT NULL,          -- posição da aba no arquivo (0 = primeira)
    nome            NVARCHAR(200) NOT NULL,
    estado          NVARCHAR(20)  NOT NULL,          -- visible | hidden | veryHidden
    linhas_dim      INT           NOT NULL,          -- dimensão declarada pela planilha
    colunas_dim     INT           NOT NULL,
    n_preenchidas   INT           NOT NULL,
    n_vazias        BIGINT        NOT NULL,          -- células da dimensão sem valor (não gravadas individualmente)
    n_formulas      INT           NOT NULL,
    n_erros         INT           NOT NULL,
    mescladas       NVARCHAR(MAX) NULL,              -- intervalos mesclados, separados por vírgula
    hash_conteudo   CHAR(64)      NOT NULL,          -- SHA-256 da serialização canônica das células da aba
    CONSTRAINT uq_bronze_aba_indice UNIQUE (arquivo_id, indice),
    CONSTRAINT uq_bronze_aba_nome   UNIQUE (arquivo_id, nome),
    CONSTRAINT ck_bronze_aba_cont CHECK (n_preenchidas >= 0 AND n_vazias >= 0 AND n_formulas >= 0 AND n_erros >= 0)
);
GO

IF OBJECT_ID(N'bronze.celula_raw', N'U') IS NULL
CREATE TABLE bronze.celula_raw (
    celula_id        BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_celula_raw PRIMARY KEY,
    carga_id         INT           NOT NULL CONSTRAINT fk_bronze_celula_raw_carga REFERENCES bronze.carga (carga_id),
    arquivo_id       INT           NOT NULL CONSTRAINT fk_bronze_celula_raw_arquivo REFERENCES bronze.arquivo (arquivo_id),
    aba_id           INT           NOT NULL CONSTRAINT fk_bronze_celula_raw_aba REFERENCES bronze.aba (aba_id),
    linha            INT           NOT NULL,
    coluna           INT           NOT NULL,
    celula           NVARCHAR(20)  NOT NULL,          -- referência A1
    eh_formula       BIT           NOT NULL,
    eh_erro          BIT           NOT NULL,          -- valor armazenado é um erro do Excel (#REF!, #DIV/0! ...)
    tipo_valor       NVARCHAR(12)  NOT NULL,          -- numero | texto | data | booleano | erro | sem_valor
    formula          NVARCHAR(MAX) NULL,              -- texto da fórmula (com "="), exatamente como no arquivo
    formula_ref      NVARCHAR(50)  NULL,              -- intervalo de uma fórmula matricial
    valor_armazenado NVARCHAR(MAX) NULL,              -- valor guardado pelo Excel (cache da fórmula, ou o próprio valor)
    CONSTRAINT uq_bronze_celula_raw_posicao UNIQUE (aba_id, linha, coluna),
    CONSTRAINT ck_bronze_celula_raw_tipo CHECK (tipo_valor IN (N'numero', N'texto', N'data', N'booleano', N'erro', N'sem_valor')),
    CONSTRAINT ck_bronze_celula_raw_formula CHECK (eh_formula = 1 OR formula IS NULL)
);
GO

IF OBJECT_ID(N'bronze.carga_arquivo', N'U') IS NULL
CREATE TABLE bronze.carga_arquivo (
    carga_arquivo_id INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_carga_arquivo PRIMARY KEY,
    carga_id         INT           NOT NULL CONSTRAINT fk_bronze_carga_arquivo_carga REFERENCES bronze.carga (carga_id),
    arquivo_id       INT           NULL     CONSTRAINT fk_bronze_carga_arquivo_arquivo REFERENCES bronze.arquivo (arquivo_id),
    sha256           CHAR(64)      NULL,             -- nulo só se o arquivo nem pôde ser lido
    nome_arquivo     NVARCHAR(260) NOT NULL,
    resultado        NVARCHAR(12)  NOT NULL,
    n_abas           INT           NULL,
    n_celulas        INT           NULL,
    n_formulas       INT           NULL,
    n_erros          INT           NULL,
    n_registros_estruturados INT   NULL,             -- linhas gravadas nas tabelas *_raw estruturadas
    iniciado_em      DATETIME2(3)  NOT NULL CONSTRAINT df_bronze_carga_arquivo_ini DEFAULT SYSUTCDATETIME(),
    finalizado_em    DATETIME2(3)  NULL,
    mensagem         NVARCHAR(2000) NULL,
    CONSTRAINT ck_bronze_carga_arquivo_res CHECK (resultado IN (N'carregado', N'duplicado', N'falhou'))
);
GO

IF OBJECT_ID(N'bronze.carga_log', N'U') IS NULL
CREATE TABLE bronze.carga_log (
    log_id       BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_bronze_carga_log PRIMARY KEY,
    carga_id     INT           NOT NULL CONSTRAINT fk_bronze_carga_log_carga REFERENCES bronze.carga (carga_id),
    ocorrido_em  DATETIME2(3)  NOT NULL CONSTRAINT df_bronze_carga_log_em DEFAULT SYSUTCDATETIME(),
    nivel        NVARCHAR(10)  NOT NULL,
    sha256       CHAR(64)      NULL,
    mensagem     NVARCHAR(2000) NOT NULL,
    CONSTRAINT ck_bronze_carga_log_nivel CHECK (nivel IN (N'info', N'aviso', N'erro'))
);
GO

/* Liga as tabelas estruturadas da 002 ao arquivo de origem e à posição na planilha. */
IF COL_LENGTH(N'bronze.obras_raw', N'arquivo_id') IS NULL
    ALTER TABLE bronze.obras_raw ADD arquivo_id INT NULL CONSTRAINT fk_bronze_obras_raw_arquivo REFERENCES bronze.arquivo (arquivo_id);
IF COL_LENGTH(N'bronze.medicoes_raw', N'arquivo_id') IS NULL
    ALTER TABLE bronze.medicoes_raw ADD arquivo_id INT NULL CONSTRAINT fk_bronze_medicoes_raw_arquivo REFERENCES bronze.arquivo (arquivo_id);
IF COL_LENGTH(N'bronze.categorias_raw', N'arquivo_id') IS NULL
    ALTER TABLE bronze.categorias_raw ADD arquivo_id INT NULL CONSTRAINT fk_bronze_categorias_raw_arquivo REFERENCES bronze.arquivo (arquivo_id);
IF COL_LENGTH(N'bronze.servicos_raw', N'arquivo_id') IS NULL
    ALTER TABLE bronze.servicos_raw ADD arquivo_id INT NULL CONSTRAINT fk_bronze_servicos_raw_arquivo REFERENCES bronze.arquivo (arquivo_id);
IF COL_LENGTH(N'bronze.valores_raw', N'arquivo_id') IS NULL
    ALTER TABLE bronze.valores_raw ADD arquivo_id INT NULL CONSTRAINT fk_bronze_valores_raw_arquivo REFERENCES bronze.arquivo (arquivo_id);
GO

IF COL_LENGTH(N'bronze.categorias_raw', N'aba_origem') IS NULL
    ALTER TABLE bronze.categorias_raw ADD aba_origem NVARCHAR(200) NULL, linha_origem INT NULL;
IF COL_LENGTH(N'bronze.servicos_raw', N'aba_origem') IS NULL
    ALTER TABLE bronze.servicos_raw ADD aba_origem NVARCHAR(200) NULL, linha_origem INT NULL;
IF COL_LENGTH(N'bronze.valores_raw', N'aba_origem') IS NULL
    ALTER TABLE bronze.valores_raw ADD aba_origem NVARCHAR(200) NULL, celula_origem NVARCHAR(20) NULL;
GO

/* Índices das chaves estrangeiras novas e das consultas por arquivo/aba. */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_arquivo_carga' AND object_id = OBJECT_ID(N'bronze.arquivo'))
    CREATE INDEX ix_bronze_arquivo_carga ON bronze.arquivo (primeira_carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_celula_raw_carga' AND object_id = OBJECT_ID(N'bronze.celula_raw'))
    CREATE INDEX ix_bronze_celula_raw_carga ON bronze.celula_raw (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_celula_raw_arquivo' AND object_id = OBJECT_ID(N'bronze.celula_raw'))
    CREATE INDEX ix_bronze_celula_raw_arquivo ON bronze.celula_raw (arquivo_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_carga_arquivo_carga' AND object_id = OBJECT_ID(N'bronze.carga_arquivo'))
    CREATE INDEX ix_bronze_carga_arquivo_carga ON bronze.carga_arquivo (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_carga_arquivo_arquivo' AND object_id = OBJECT_ID(N'bronze.carga_arquivo'))
    CREATE INDEX ix_bronze_carga_arquivo_arquivo ON bronze.carga_arquivo (arquivo_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_carga_log_carga' AND object_id = OBJECT_ID(N'bronze.carga_log'))
    CREATE INDEX ix_bronze_carga_log_carga ON bronze.carga_log (carga_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_obras_raw_arquivo' AND object_id = OBJECT_ID(N'bronze.obras_raw'))
    CREATE INDEX ix_bronze_obras_raw_arquivo ON bronze.obras_raw (arquivo_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_medicoes_raw_arquivo' AND object_id = OBJECT_ID(N'bronze.medicoes_raw'))
    CREATE INDEX ix_bronze_medicoes_raw_arquivo ON bronze.medicoes_raw (arquivo_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_categorias_raw_arquivo' AND object_id = OBJECT_ID(N'bronze.categorias_raw'))
    CREATE INDEX ix_bronze_categorias_raw_arquivo ON bronze.categorias_raw (arquivo_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_servicos_raw_arquivo' AND object_id = OBJECT_ID(N'bronze.servicos_raw'))
    CREATE INDEX ix_bronze_servicos_raw_arquivo ON bronze.servicos_raw (arquivo_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_bronze_valores_raw_arquivo' AND object_id = OBJECT_ID(N'bronze.valores_raw'))
    CREATE INDEX ix_bronze_valores_raw_arquivo ON bronze.valores_raw (arquivo_id);
GO
-- databuild migration: 010_silver_processamento
/* 010 - Execução da promoção, origem Bronze e escrita JDBC dos valores tipados. */

IF OBJECT_ID(N'silver.execucao', N'U') IS NULL
CREATE TABLE silver.execucao (
    execucao_id CHAR(32) NOT NULL CONSTRAINT pk_silver_execucao PRIMARY KEY,
    manifesto CHAR(64) NOT NULL,
    versao NVARCHAR(32) NOT NULL,
    status NVARCHAR(12) NOT NULL,
    n_arquivos INT NOT NULL,
    iniciada_em DATETIME2(3) NOT NULL CONSTRAINT df_silver_execucao_inicio DEFAULT SYSUTCDATETIME(),
    finalizada_em DATETIME2(3) NULL,
    etapa NVARCHAR(30) NOT NULL,
    erro_tipo NVARCHAR(80) NULL,
    CONSTRAINT ck_silver_execucao_status CHECK (status IN (N'iniciada', N'concluida', N'falhou'))
);
CREATE UNIQUE INDEX ux_silver_execucao_manifesto ON silver.execucao (manifesto) WHERE status = N'concluida';
GO

ALTER TABLE silver.medicao ADD
    execucao_id CHAR(32) NULL CONSTRAINT fk_silver_medicao_execucao REFERENCES silver.execucao(execucao_id),
    arquivo_origem_id INT NULL CONSTRAINT fk_silver_medicao_arquivo REFERENCES bronze.arquivo(arquivo_id);
ALTER TABLE silver.medicao ALTER COLUMN contrato_total DECIMAL(18,2) NULL;
GO

CREATE UNIQUE INDEX ux_silver_medicao_arquivo ON silver.medicao(arquivo_origem_id) WHERE arquivo_origem_id IS NOT NULL;

ALTER TABLE silver.item_medicao ADD
    aba_origem_id INT NULL CONSTRAINT fk_silver_item_aba REFERENCES bronze.aba(aba_id),
    linha_origem INT NULL,
    celula_origem NVARCHAR(30) NULL;

IF OBJECT_ID(N'silver.medicao_origem', N'U') IS NULL
CREATE TABLE silver.medicao_origem (
    medicao_id INT NOT NULL CONSTRAINT fk_silver_medicao_origem_medicao REFERENCES silver.medicao(medicao_id),
    campo NVARCHAR(30) NOT NULL,
    aba_origem_id INT NOT NULL CONSTRAINT fk_silver_medicao_origem_aba REFERENCES bronze.aba(aba_id),
    linha_origem INT NOT NULL,
    celula_origem NVARCHAR(30) NOT NULL,
    CONSTRAINT pk_silver_medicao_origem PRIMARY KEY (medicao_id, campo)
);
GO

ALTER TABLE silver.valor_item ADD
    celula_origem NVARCHAR(30) NULL,
    situacao NVARCHAR(22) NULL CONSTRAINT ck_silver_valor_item_situacao
        CHECK (situacao IN (N'pendente_contratual', N'pendente_dados', N'com_ocorrencia', N'sem_ocorrencia'));
ALTER TABLE silver.valor_item DROP CONSTRAINT ck_silver_valor_item_campo;
ALTER TABLE silver.valor_item ADD CONSTRAINT ck_silver_valor_item_campo CHECK (campo IN
    (N'valor_contrato', N'val_ant', N'val_med', N'val_ac', N'saldo', N'qtd_contrato', N'preco',
     N'qtd_ant', N'qtd_med', N'qtd_ac', N'saldo_pct'));

ALTER TABLE silver.formula_item DROP CONSTRAINT ck_silver_formula_item_campo;
ALTER TABLE silver.formula_item ADD CONSTRAINT ck_silver_formula_item_campo CHECK (campo IN
    (N'valor_contrato', N'val_ant', N'val_med', N'val_ac', N'saldo', N'qtd_contrato', N'preco',
     N'qtd_ant', N'qtd_med', N'qtd_ac', N'saldo_pct'));

IF OBJECT_ID(N'silver.ocorrencia_origem', N'U') IS NULL
CREATE TABLE silver.ocorrencia_origem (
    ocorrencia_id NVARCHAR(20) NOT NULL CONSTRAINT fk_silver_ocorrencia_origem_ocorrencia REFERENCES silver.ocorrencia(ocorrencia_id),
    aba_origem_id INT NOT NULL CONSTRAINT fk_silver_ocorrencia_origem_aba REFERENCES bronze.aba(aba_id),
    linha_origem INT NOT NULL,
    celula_origem NVARCHAR(30) NOT NULL,
    papel NVARCHAR(10) NOT NULL,
    CONSTRAINT pk_silver_ocorrencia_origem PRIMARY KEY (ocorrencia_id, aba_origem_id, celula_origem, papel),
    CONSTRAINT ck_silver_ocorrencia_origem_papel CHECK (papel IN (N'alvo', N'anterior', N'contexto'))
);
CREATE UNIQUE INDEX ux_silver_ocorrencia_impacto
    ON silver.ocorrencia (medicao_id, aba, celula) WHERE contabiliza_impacto = 1;
GO

IF OBJECT_ID(N'silver.stg_valor_item', N'U') IS NULL
CREATE TABLE silver.stg_valor_item (
    execucao_id CHAR(32) NOT NULL CONSTRAINT fk_silver_stg_valor_execucao REFERENCES silver.execucao(execucao_id),
    arquivo_id INT NOT NULL,
    codigo NVARCHAR(40) NOT NULL,
    campo NVARCHAR(20) NOT NULL,
    valor_armazenado DECIMAL(18,4) NULL,
    valor_recalculado DECIMAL(18,4) NULL,
    formula_texto NVARCHAR(1000) NULL,
    celula_origem NVARCHAR(30) NOT NULL,
    situacao NVARCHAR(22) NOT NULL,
    CONSTRAINT pk_silver_stg_valor PRIMARY KEY (execucao_id, arquivo_id, codigo, campo)
);
-- databuild migration: 011_silver_indices
/* 011 - Índices nas FKs de origem e execução da Silver. */

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID(N'silver.medicao') AND name=N'ix_silver_medicao_execucao')
    CREATE INDEX ix_silver_medicao_execucao ON silver.medicao(execucao_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID(N'silver.item_medicao') AND name=N'ix_silver_item_medicao_aba')
    CREATE INDEX ix_silver_item_medicao_aba ON silver.item_medicao(aba_origem_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID(N'silver.medicao_origem') AND name=N'ix_silver_medicao_origem_aba')
    CREATE INDEX ix_silver_medicao_origem_aba ON silver.medicao_origem(aba_origem_id);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID(N'silver.ocorrencia_origem') AND name=N'ix_silver_ocorrencia_origem_aba')
    CREATE INDEX ix_silver_ocorrencia_origem_aba ON silver.ocorrencia_origem(aba_origem_id);
-- databuild migration: 012_gold_publicacao
/* 012 - Publicação da execução Silver na Gold, pendências e indicadores por medição. */

IF EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID(N'gold.fact_medicao')
           AND name = N'contrato_total' AND is_nullable = 0)
    ALTER TABLE gold.fact_medicao ALTER COLUMN contrato_total DECIMAL(18,2) NULL;
GO

IF OBJECT_ID(N'gold.publicacao', N'U') IS NULL
CREATE TABLE gold.publicacao (
    publicacao_id TINYINT NOT NULL CONSTRAINT pk_gold_publicacao PRIMARY KEY,
    execucao_id CHAR(32) NOT NULL,
    publicado_em DATETIME2(3) NOT NULL CONSTRAINT df_gold_publicacao_em DEFAULT SYSUTCDATETIME(),
    CONSTRAINT uq_gold_publicacao_execucao UNIQUE (execucao_id),
    CONSTRAINT fk_gold_publicacao_execucao FOREIGN KEY (execucao_id) REFERENCES silver.execucao(execucao_id),
    CONSTRAINT ck_gold_publicacao_unica CHECK (publicacao_id = 1)
);
GO

IF OBJECT_ID(N'gold.fact_pendencia_valor', N'U') IS NULL
CREATE TABLE gold.fact_pendencia_valor (
    medicao_key INT NOT NULL,
    item_key INT NOT NULL,
    campo NVARCHAR(20) NOT NULL,
    situacao NVARCHAR(22) NOT NULL,
    CONSTRAINT pk_gold_fact_pendencia_valor PRIMARY KEY (medicao_key, item_key, campo),
    CONSTRAINT fk_gold_pendencia_valor FOREIGN KEY (medicao_key, item_key)
        REFERENCES gold.fact_valor_item(medicao_key, item_key),
    CONSTRAINT ck_gold_pendencia_situacao CHECK (situacao IN (N'pendente_dados', N'pendente_contratual'))
);
GO

CREATE OR ALTER VIEW gold.vw_qualidade_medicao AS
WITH ocorrencias AS (
    SELECT o.medicao_key, COUNT(*) AS ocorrencias,
           SUM(CASE WHEN c.classe = N'comprovado' THEN 1 ELSE 0 END) AS comprovadas,
           SUM(CASE WHEN c.classe = N'suspeita' THEN 1 ELSE 0 END) AS suspeitas,
           SUM(CASE WHEN c.classe = N'excecao_legitima' THEN 1 ELSE 0 END) AS excecoes,
           SUM(CASE WHEN c.classe = N'depende_validacao_contratual' THEN 1 ELSE 0 END) AS contratuais,
           SUM(CASE WHEN ca.causa = N'cascata' THEN 1 ELSE 0 END) AS cascatas,
           SUM(CONVERT(INT, o.contabiliza_impacto)) AS impactos_contabilizados,
           SUM(o.impacto_contabilizado) AS impacto_contabilizado
    FROM gold.fact_ocorrencia o
    JOIN gold.dim_classe c ON c.classe_key = o.classe_key
    JOIN gold.dim_causa ca ON ca.causa_key = o.causa_key
    GROUP BY o.medicao_key
), pendencias AS (
    SELECT medicao_key,
           SUM(CASE WHEN situacao = N'pendente_dados' THEN 1 ELSE 0 END) AS valores_pendentes_dados,
           SUM(CASE WHEN situacao = N'pendente_contratual' THEN 1 ELSE 0 END) AS valores_pendentes_contrato
    FROM gold.fact_pendencia_valor
    GROUP BY medicao_key
)
SELECT f.medicao_key, f.obra_key, f.data_key, m.numero, m.rotulo, f.n_servicos, f.n_categorias,
       COALESCE(o.ocorrencias, 0) AS ocorrencias, COALESCE(o.comprovadas, 0) AS comprovadas,
       COALESCE(o.suspeitas, 0) AS suspeitas, COALESCE(o.excecoes, 0) AS excecoes,
       COALESCE(o.contratuais, 0) AS contratuais, COALESCE(o.cascatas, 0) AS cascatas,
       COALESCE(o.impactos_contabilizados, 0) AS impactos_contabilizados,
       COALESCE(o.impacto_contabilizado, CAST(0 AS DECIMAL(38,2))) AS impacto_contabilizado,
       COALESCE(p.valores_pendentes_dados, 0) AS valores_pendentes_dados,
       COALESCE(p.valores_pendentes_contrato, 0) AS valores_pendentes_contrato
FROM gold.fact_medicao f
JOIN gold.dim_medicao m ON m.medicao_key = f.medicao_key
LEFT JOIN ocorrencias o ON o.medicao_key = f.medicao_key
LEFT JOIN pendencias p ON p.medicao_key = f.medicao_key;
GO

CREATE OR ALTER PROCEDURE gold.usp_publicar_execucao
    @execucao_id CHAR(32)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @lock INT, @n INT, @publicada CHAR(32);
        EXEC @lock = sys.sp_getapplock @Resource = N'DataBuild.Gold', @LockMode = N'Exclusive',
            @LockOwner = N'Transaction', @LockTimeout = 0;
        IF @lock < 0 THROW 51100, N'Já existe uma publicação Gold em execução.', 1;

        EXEC @lock = sys.sp_getapplock @Resource = N'DataBuild.Silver', @LockMode = N'Shared',
            @LockOwner = N'Transaction', @LockTimeout = 0;
        IF @lock < 0 THROW 51100, N'Uma publicação Silver está em execução.', 1;

        SELECT @n = e.n_arquivos
        FROM silver.execucao e WHERE e.execucao_id = @execucao_id AND e.status = N'concluida';
        IF @n IS NULL OR @n <= 0
            THROW 51101, N'A execução Silver precisa estar concluída e conter medições.', 1;
        IF @n <> (SELECT COUNT(*) FROM silver.medicao WHERE execucao_id = @execucao_id)
            OR EXISTS (SELECT 1 FROM silver.medicao WHERE execucao_id IS NULL OR execucao_id <> @execucao_id)
            THROW 51102, N'As medições Silver precisam pertencer integralmente à execução selecionada.', 1;

        SELECT @publicada = execucao_id FROM gold.publicacao WHERE publicacao_id = 1;
        IF @publicada IS NOT NULL
        BEGIN
            IF @publicada <> @execucao_id THROW 51103, N'A Gold já contém outra publicação.', 1;
            COMMIT TRANSACTION;
            SELECT N'inalterada' AS status, @execucao_id AS execucao_id;
            RETURN;
        END;

        /* A rotina dimensional legada reconstrói fatos. Cada tabela de destino precisa estar vazia. */
        IF EXISTS (SELECT 1 FROM gold.fact_medicao WITH (TABLOCKX, HOLDLOCK))
            OR EXISTS (SELECT 1 FROM gold.fact_valor_item WITH (TABLOCKX, HOLDLOCK))
            OR EXISTS (SELECT 1 FROM gold.fact_ocorrencia WITH (TABLOCKX, HOLDLOCK))
            OR EXISTS (SELECT 1 FROM gold.bridge_cascata_primaria WITH (TABLOCKX, HOLDLOCK))
            OR EXISTS (SELECT 1 FROM gold.fact_pendencia_valor WITH (TABLOCKX, HOLDLOCK))
            OR EXISTS (SELECT 1 FROM gold.dim_medicao)
            OR EXISTS (SELECT 1 FROM gold.dim_regra)
            OR EXISTS (SELECT 1 FROM gold.dim_obra WHERE obra_key <> -1)
            OR EXISTS (SELECT 1 FROM gold.dim_item WHERE item_key <> -1)
            THROW 51104, N'A Gold contém registros sem publicação registrada.', 1;

        IF EXISTS (SELECT 1 FROM silver.vw_qualidade_cascata_sem_causa)
            OR EXISTS (SELECT 1 FROM silver.vw_qualidade_impacto_duplicado)
            OR EXISTS (SELECT 1 FROM silver.ocorrencia WHERE contabiliza_impacto = 1
                AND (causa <> N'primaria' OR classe <> N'comprovado'))
            THROW 51105, N'A origem Silver falhou nas verificações de impacto ou de cascatas.', 1;

        EXEC gold.usp_carregar_gold;

        INSERT gold.fact_pendencia_valor (medicao_key, item_key, campo, situacao)
        SELECT m.medicao_key, d.item_key, v.campo, v.situacao
        FROM silver.valor_item v
        JOIN silver.item_medicao i ON i.item_id = v.item_id
        JOIN gold.dim_medicao m ON m.medicao_id_origem = i.medicao_id
        JOIN gold.dim_item d ON d.obra_key = m.obra_key AND d.codigo = i.codigo
        WHERE v.situacao IN (N'pendente_dados', N'pendente_contratual');

        IF @n <> (SELECT COUNT(*) FROM gold.fact_medicao)
            OR (SELECT COUNT(DISTINCT item_id) FROM silver.valor_item) <> (SELECT COUNT(*) FROM gold.fact_valor_item)
            OR (SELECT COUNT(*) FROM silver.ocorrencia) <> (SELECT COUNT(*) FROM gold.fact_ocorrencia)
            OR (SELECT COUNT(*) FROM silver.ocorrencia_causa_raiz) <> (SELECT COUNT(*) FROM gold.bridge_cascata_primaria)
            OR (SELECT COUNT(*) FROM silver.valor_item WHERE situacao IN (N'pendente_dados', N'pendente_contratual'))
                <> (SELECT COUNT(*) FROM gold.fact_pendencia_valor)
            OR (SELECT COALESCE(SUM(diferenca), 0) FROM silver.ocorrencia WHERE contabiliza_impacto = 1)
                <> (SELECT COALESCE(SUM(impacto_contabilizado), 0) FROM gold.fact_ocorrencia)
            THROW 51106, N'A reconciliação Gold/Silver falhou durante a publicação.', 1;

        INSERT gold.publicacao (publicacao_id, execucao_id) VALUES (1, @execucao_id);
        COMMIT TRANSACTION;
        SELECT N'concluida' AS status, @execucao_id AS execucao_id;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH;
END;
GO

/* O login de pipeline chama a publicação protegida. A cadeia de propriedade mantém a chamada interna. */
DENY EXECUTE ON OBJECT::gold.usp_carregar_gold TO rl_databuild_pipeline;
GO
-- databuild migration: 013_gold_auditoria
/* Publica somente as projeções necessárias ao relatório, pelo encadeamento
   de propriedade dos esquemas. Nenhum dado das tabelas é alterado. */
CREATE OR ALTER VIEW gold.vw_catalogo_regra AS
SELECT g.regra_key, g.regra_id, g.versao, g.categoria, g.titulo,
       s.descricao AS explicacao, c.rotulo AS classe_padrao,
       v.rotulo AS severidade_padrao, g.usa_recalculo
FROM gold.dim_regra g
LEFT JOIN silver.regra s ON s.regra_id = g.regra_id AND s.versao = g.versao
LEFT JOIN gold.dim_classe c ON c.classe = g.classe_padrao
LEFT JOIN gold.dim_severidade v ON v.severidade = g.severidade_padrao;
GO

CREATE OR ALTER VIEW gold.vw_auditoria_ocorrencia AS
WITH vinculos AS (
    SELECT b.cascata_key AS ocorrencia_key, b.primaria_key AS relacionada_key, 1 AS eh_raiz
    FROM gold.bridge_cascata_primaria b
    UNION ALL
    SELECT b.primaria_key, b.cascata_key, 0 FROM gold.bridge_cascata_primaria b
), relacionados AS (
    SELECT v.ocorrencia_key, v.eh_raiz,
           STRING_AGG(CONVERT(NVARCHAR(MAX), CONCAT(o.ocorrencia_id, N' · ', m.rotulo,
               N' · ', r.titulo, COALESCE(N' · ' + o.aba, N''),
               COALESCE(N'!' + o.celula, N''))), NCHAR(10))
               WITHIN GROUP (ORDER BY m.numero, o.ocorrencia_id) AS lista
    FROM vinculos v
    JOIN gold.fact_ocorrencia o ON o.ocorrencia_key = v.relacionada_key
    JOIN gold.dim_medicao m ON m.medicao_key = o.medicao_key
    JOIN gold.dim_regra r ON r.regra_key = o.regra_key
    GROUP BY v.ocorrencia_key, v.eh_raiz
), referencias AS (
    SELECT x.ocorrencia_id,
           STRING_AGG(CONVERT(NVARCHAR(MAX), CONCAT(x.papel, N' · ',
               COALESCE(f.medicao_id, N'Medição'), N' · Arquivo ', f.arquivo_id,
               N' · ', a.nome, N'!', x.celula_origem)), NCHAR(10))
               WITHIN GROUP (ORDER BY x.papel, f.arquivo_id, a.nome, x.linha_origem, x.celula_origem) AS lista
    FROM silver.ocorrencia_origem x
    JOIN bronze.aba a ON a.aba_id = x.aba_origem_id
    JOIN bronze.arquivo f ON f.arquivo_id = a.arquivo_id
    WHERE x.papel <> N'alvo'
    GROUP BY x.ocorrencia_id
)
SELECT g.ocorrencia_id, g.medicao_key, g.item_key, g.regra_key, g.classe_key,
       g.severidade_key, g.causa_key, g.campo, g.celula, g.aba,
       g.contabiliza_impacto, g.impacto_contabilizado,
       CASE WHEN f.arquivo_id IS NOT NULL THEN CONCAT(N'Arquivo ', f.arquivo_id) END AS arquivo,
       COALESCE(x.linha_origem, raw.linha) AS linha,
       i.codigo AS codigo_item, i.codigo_servico_ref,
       CASE WHEN p.item_id IS NOT NULL THEN CONCAT(p.codigo, N' · ', p.descricao)
            WHEN i.tipo IN (N'secao', N'lote') THEN CONCAT(i.codigo, N' · ', i.descricao) END AS categoria_item,
       i.descricao AS descricao_item,
       s.descricao AS inconsistencia,
       CASE WHEN raw.formula LIKE N'%[[]%' OR raw.formula LIKE N'%://%'
                  OR raw.formula LIKE N'%"%' OR raw.formula LIKE N'%\%'
                  OR REPLACE(REPLACE(REPLACE(REPLACE(raw.formula, N'''Resumo Medição''!', N''),
                       N'''03-CONTROLE FINANCEIRO''!', N''), N'#REF!', N''), N'#DIV/0!', N'') LIKE N'%!%'
            THEN N'(restrita · consulte a célula de origem)' ELSE raw.formula END AS formula_original,
       CASE WHEN r.regra_id = N'vínculo_para_linha_errada' AND alvo.celula_origem IS NOT NULL
                  AND resumo.arquivo_id = f.arquivo_id
            THEN CONCAT(N'=''', REPLACE(resumo.nome, N'''', N''''''), N'''!', alvo.celula_origem)
       END AS formula_esperada,
       COALESCE(CASE WHEN raw.tipo_valor = N'numero' THEN TRY_CONVERT(DECIMAL(18,4), raw.valor_armazenado) END,
                g.valor_original) AS valor_original,
       CASE WHEN raw.tipo_valor IN (N'erro', N'data', N'booleano') THEN raw.valor_armazenado END AS original_nao_numerico,
       v.valor_recalculado, g.valor_esperado AS referencia_regra, g.diferenca AS divergencia_financeira,
       CASE WHEN g.contabiliza_impacto = 1 THEN g.impacto_contabilizado END AS impacto_auditado,
       raiz.lista AS causas_raiz, efeito.lista AS efeitos_cascata, refs.lista AS outras_origens,
       CASE WHEN c.classe = N'depende_validacao_contratual'
                 THEN CONCAT(N'Confirme a documentação contratual antes de alterar a planilha. ', s.sugestao)
            WHEN c.classe = N'suspeita'
                 THEN CONCAT(N'Confirme a inconsistência antes de alterar a planilha. ', s.sugestao)
            WHEN ca.causa = N'cascata'
                 THEN N'Revise primeiro as ocorrências de origem indicadas e recalcule a planilha.'
            ELSE s.sugestao END AS recomendacao
FROM gold.fact_ocorrencia g
JOIN gold.dim_regra r ON r.regra_key = g.regra_key
JOIN gold.dim_classe c ON c.classe_key = g.classe_key
JOIN gold.dim_causa ca ON ca.causa_key = g.causa_key
LEFT JOIN silver.ocorrencia s ON s.ocorrencia_id = g.ocorrencia_id
LEFT JOIN silver.medicao m ON m.medicao_id = s.medicao_id
LEFT JOIN bronze.arquivo f ON f.arquivo_id = m.arquivo_origem_id
LEFT JOIN bronze.aba a ON a.arquivo_id = f.arquivo_id AND a.nome = s.aba
LEFT JOIN silver.ocorrencia_origem x ON x.ocorrencia_id = s.ocorrencia_id AND x.papel = N'alvo'
    AND x.aba_origem_id = a.aba_id AND x.celula_origem = s.celula
LEFT JOIN bronze.celula_raw raw ON raw.aba_id = a.aba_id AND raw.celula = s.celula
LEFT JOIN silver.item_medicao i ON i.item_id = s.item_id
LEFT JOIN silver.item_medicao p ON p.item_id = i.pai_item_id
OUTER APPLY (
    SELECT MAX(v.valor_recalculado) AS valor_recalculado
    FROM silver.valor_item v
    WHERE v.item_id = i.item_id AND i.aba_origem_id = a.aba_id AND v.celula_origem = s.celula
    HAVING COUNT(*) = 1
) v
LEFT JOIN silver.item_medicao t ON t.medicao_id = s.medicao_id AND t.codigo = N'TOTAL'
    AND r.regra_id = N'vínculo_para_linha_errada'
LEFT JOIN silver.valor_item alvo ON alvo.item_id = t.item_id AND alvo.campo = N'val_med'
LEFT JOIN bronze.aba resumo ON resumo.aba_id = t.aba_origem_id
LEFT JOIN relacionados raiz ON raiz.ocorrencia_key = g.ocorrencia_key AND raiz.eh_raiz = 1
LEFT JOIN relacionados efeito ON efeito.ocorrencia_key = g.ocorrencia_key AND efeito.eh_raiz = 0
LEFT JOIN referencias refs ON refs.ocorrencia_id = g.ocorrencia_id;
GO
-- databuild migration: 014_gold_formula_padrao
/* O motor gravou o padrão dominante em notação relativa nas evidências da Silver.
   Expande somente operações aritméticas com referências relativas da própria linha. */
CREATE OR ALTER FUNCTION gold.ufn_formula_padrao_linha(
    @modelo NVARCHAR(4000), @linha INT, @coluna INT
) RETURNS NVARCHAR(4000)
AS
BEGIN
    IF @modelo IS NULL OR LEFT(@modelo, 1) <> N'=' OR @linha NOT BETWEEN 1 AND 1048576
        OR @coluna NOT BETWEEN 1 AND 16384 RETURN NULL;

    DECLARE @inicio INT = CHARINDEX(N'R[0]C[', @modelo),
            @fim INT, @alvo INT, @letras NVARCHAR(3), @deslocamento NVARCHAR(4000),
            @resultado NVARCHAR(4000) = N'', @estrutura NVARCHAR(4000) = N'',
            @permitidos NVARCHAR(30) = N'0123456789=+*/^().,;<>% -';
    IF @inicio = 0 RETURN NULL;
    WHILE @inicio > 0
    BEGIN
        SET @fim = CHARINDEX(N']', @modelo, @inicio + 6);
        IF @fim <= @inicio + 6 RETURN NULL;
        SET @deslocamento = SUBSTRING(@modelo, @inicio + 6, @fim - @inicio - 6);
        IF @deslocamento COLLATE Latin1_General_100_BIN2 LIKE N'%[^0-9-]%'
            OR LEN(@deslocamento) > 6 RETURN NULL;
        SET @alvo = @coluna + TRY_CONVERT(INT, @deslocamento);
        IF @alvo IS NULL OR @alvo NOT BETWEEN 1 AND 16384 OR @alvo = @coluna RETURN NULL;
        SET @letras = N'';
        WHILE @alvo > 0
        BEGIN
            SET @letras = NCHAR(65 + (@alvo - 1) % 26) + @letras;
            SET @alvo = (@alvo - 1) / 26;
        END;
        SET @resultado = @resultado + LEFT(@modelo, @inicio - 1) + @letras + CONVERT(NVARCHAR(7), @linha);
        SET @estrutura = @estrutura + LEFT(@modelo, @inicio - 1) + N'0';
        SET @modelo = SUBSTRING(@modelo, @fim + 1, 4000);
        SET @inicio = CHARINDEX(N'R[0]C[', @modelo);
    END;

    SET @estrutura = REPLACE(REPLACE(REPLACE(REPLACE(@estrutura + @modelo,
        N'TRUNC(', N'('), N'ROUND(', N'('), N'IFERROR(', N'('), N'IF(', N'(');
    IF REPLACE(TRANSLATE(@estrutura COLLATE Latin1_General_100_BIN2,
                  @permitidos, REPLICATE(N'0', LEN(@permitidos))), N'0', N'') <> N'' RETURN NULL;
    SET @resultado = @resultado + @modelo;
    RETURN @resultado;
END;
GO

CREATE OR ALTER VIEW gold.vw_detalhe_ocorrencia AS
WITH padroes AS (
SELECT s.ocorrencia_id, formula.formula_a1 AS formula_padrao
FROM silver.ocorrencia s
JOIN silver.medicao m ON m.medicao_id = s.medicao_id
JOIN bronze.aba a ON a.arquivo_id = m.arquivo_origem_id AND a.nome = s.aba
JOIN silver.ocorrencia_origem x ON x.ocorrencia_id = s.ocorrencia_id AND x.papel = N'alvo'
    AND x.aba_origem_id = a.aba_id AND x.celula_origem = s.celula
CROSS APPLY (VALUES (PATINDEX(N'%[0-9]%', x.celula_origem),
    CHARINDEX(CASE WHEN s.regra_id = N'folha_com_somatório' THEN N' | atual=' ELSE N' (' END, s.evidencia)
)) pos(inicio_linha, fim_modelo)
CROSS APPLY (VALUES (
    CASE WHEN pos.inicio_linha = 2 THEN UNICODE(LEFT(x.celula_origem, 1)) - 64
         WHEN pos.inicio_linha = 3 THEN (UNICODE(LEFT(x.celula_origem, 1)) - 64) * 26
                                      + UNICODE(SUBSTRING(x.celula_origem, 2, 1)) - 64 END,
    SUBSTRING(s.evidencia, 8, CASE WHEN pos.fim_modelo > 8 THEN pos.fim_modelo - 8 ELSE 0 END)
)) origem(coluna, modelo)
CROSS APPLY (VALUES (gold.ufn_formula_padrao_linha(origem.modelo, x.linha_origem, origem.coluna))) formula(formula_a1)
WHERE s.classe = N'comprovado'
    AND s.regra_id IN (N'fórmula_ausente_ou_divergente', N'folha_com_somatório')
    AND s.evidencia LIKE N'padrão=%'
    AND formula.formula_a1 IS NOT NULL
)
SELECT a.*, COALESCE(a.formula_esperada, p.formula_padrao) AS formula_para_revisao,
       CASE WHEN a.formula_esperada IS NOT NULL THEN N'Destino do vínculo confirmado'
            WHEN p.formula_padrao IS NOT NULL THEN N'Padrão dominante entre linhas equivalentes' END AS base_formula
FROM gold.vw_auditoria_ocorrencia a
LEFT JOIN padroes p ON p.ocorrencia_id = a.ocorrencia_id;
GO
-- databuild migration: 015_auditoria_completa_gold
/* 015 - Extensões de auditoria explicável na Silver e visões analíticas da Gold.
   Preserva compatibilidade integral com cargas existentes e testes sintéticos. */

IF COL_LENGTH(N'silver.regra', N'como_funciona') IS NULL
    ALTER TABLE silver.regra ADD como_funciona NVARCHAR(1000) NULL;
GO
IF COL_LENGTH(N'silver.regra', N'por_que_importa') IS NULL
    ALTER TABLE silver.regra ADD por_que_importa NVARCHAR(1000) NULL;
GO
IF COL_LENGTH(N'silver.regra', N'exemplo_pratico') IS NULL
    ALTER TABLE silver.regra ADD exemplo_pratico NVARCHAR(1000) NULL;
GO

IF COL_LENGTH(N'silver.valor_item', N'valor_referencia_local') IS NULL
    ALTER TABLE silver.valor_item ADD valor_referencia_local DECIMAL(18,4) NULL;
GO
IF COL_LENGTH(N'silver.valor_item', N'motivo_valor') IS NULL
    ALTER TABLE silver.valor_item ADD motivo_valor NVARCHAR(500) NULL;
GO

IF COL_LENGTH(N'silver.stg_valor_item', N'valor_referencia_local') IS NULL
    ALTER TABLE silver.stg_valor_item ADD valor_referencia_local DECIMAL(18,4) NULL;
GO
IF COL_LENGTH(N'silver.stg_valor_item', N'motivo_valor') IS NULL
    ALTER TABLE silver.stg_valor_item ADD motivo_valor NVARCHAR(500) NULL;
GO

IF COL_LENGTH(N'silver.ocorrencia', N'por_que_aconteceu') IS NULL
    ALTER TABLE silver.ocorrencia ADD por_que_aconteceu NVARCHAR(2000) NULL;
GO
IF COL_LENGTH(N'silver.ocorrencia', N'formula_esperada') IS NULL
    ALTER TABLE silver.ocorrencia ADD formula_esperada NVARCHAR(1000) NULL;
GO
IF COL_LENGTH(N'silver.ocorrencia', N'motivo_formula_ou_valor') IS NULL
    ALTER TABLE silver.ocorrencia ADD motivo_formula_ou_valor NVARCHAR(1000) NULL;
GO
IF COL_LENGTH(N'silver.ocorrencia', N'valor_referencia_local') IS NULL
    ALTER TABLE silver.ocorrencia ADD valor_referencia_local DECIMAL(18,2) NULL;
GO
IF COL_LENGTH(N'silver.ocorrencia', N'celulas_dependentes') IS NULL
    ALTER TABLE silver.ocorrencia ADD celulas_dependentes NVARCHAR(2000) NULL;
GO

CREATE OR ALTER VIEW gold.vw_catalogo_regra AS
SELECT g.regra_key, g.regra_id, g.versao, g.categoria, g.titulo,
       s.descricao AS explicacao,
       s.como_funciona,
       s.por_que_importa,
       s.exemplo_pratico,
       c.rotulo AS classe_padrao,
       v.rotulo AS severidade_padrao,
       g.usa_recalculo
FROM gold.dim_regra g
LEFT JOIN silver.regra s ON s.regra_id = g.regra_id AND s.versao = g.versao
LEFT JOIN gold.dim_classe c ON c.classe = g.classe_padrao
LEFT JOIN gold.dim_severidade v ON v.severidade = g.severidade_padrao;
GO

CREATE OR ALTER VIEW gold.vw_detalhe_ocorrencia AS
WITH padroes AS (
    SELECT s.ocorrencia_id, formula.formula_a1 AS formula_padrao
    FROM silver.ocorrencia s
    JOIN silver.medicao m ON m.medicao_id = s.medicao_id
    JOIN bronze.aba a ON a.arquivo_id = m.arquivo_origem_id AND a.nome = s.aba
    JOIN silver.ocorrencia_origem x ON x.ocorrencia_id = s.ocorrencia_id AND x.papel = N'alvo'
        AND x.aba_origem_id = a.aba_id AND x.celula_origem = s.celula
    CROSS APPLY (VALUES (PATINDEX(N'%[0-9]%', x.celula_origem),
        CHARINDEX(CASE WHEN s.regra_id = N'folha_com_somatório' THEN N' | atual=' ELSE N' (' END, s.evidencia)
    )) pos(inicio_linha, fim_modelo)
    CROSS APPLY (VALUES (
        CASE WHEN pos.inicio_linha = 2 THEN UNICODE(LEFT(x.celula_origem, 1)) - 64
             WHEN pos.inicio_linha = 3 THEN (UNICODE(LEFT(x.celula_origem, 1)) - 64) * 26
                                          + UNICODE(SUBSTRING(x.celula_origem, 2, 1)) - 64 END,
        SUBSTRING(s.evidencia, 8, CASE WHEN pos.fim_modelo > 8 THEN pos.fim_modelo - 8 ELSE 0 END)
    )) origem(coluna, modelo)
    CROSS APPLY (VALUES (gold.ufn_formula_padrao_linha(origem.modelo, x.linha_origem, origem.coluna))) formula(formula_a1)
    WHERE s.classe = N'comprovado'
        AND s.regra_id IN (N'fórmula_ausente_ou_divergente', N'folha_com_somatório')
        AND s.evidencia LIKE N'padrão=%'
        AND formula.formula_a1 IS NOT NULL
)
SELECT a.*,
       CASE WHEN sx.formula_esperada LIKE N'%[[]%' OR sx.formula_esperada LIKE N'%://%'
                 OR sx.formula_esperada LIKE N'%"%' OR sx.formula_esperada LIKE N'%\%'
            THEN NULL
            ELSE COALESCE(sx.formula_esperada, a.formula_esperada, p.formula_padrao)
       END AS formula_para_revisao,
       CASE WHEN sx.formula_esperada IS NOT NULL THEN N'Estrutura e hierarquia da planilha'
            WHEN a.formula_esperada IS NOT NULL THEN N'Destino do vínculo confirmado'
            WHEN p.formula_padrao IS NOT NULL THEN N'Padrão dominante entre linhas equivalentes'
       END AS base_formula,
       COALESCE(sx.por_que_aconteceu, a.inconsistencia) AS por_que_aconteceu,
       sx.motivo_formula_ou_valor,
       sx.valor_referencia_local,
       COALESCE(sx.celulas_dependentes, a.efeitos_cascata) AS celulas_dependentes,
       CONCAT(dm.rotulo, N' · ', COALESCE(a.aba, N'Resumo Medição'),
              CASE WHEN a.celula IS NOT NULL AND LEN(a.celula) > 0 THEN CONCAT(N' · Célula ', a.celula) ELSE N'' END) AS localizacao
FROM gold.vw_auditoria_ocorrencia a
JOIN gold.dim_medicao dm ON dm.medicao_key = a.medicao_key
LEFT JOIN silver.ocorrencia sx ON sx.ocorrencia_id = a.ocorrencia_id
LEFT JOIN padroes p ON p.ocorrencia_id = a.ocorrencia_id;
GO

CREATE OR ALTER VIEW gold.vw_valor_item_detalhe AS
SELECT dm.medicao_key, di.item_key, v.campo, v.celula_origem,
       v.valor_armazenado, v.valor_referencia_local, v.valor_recalculado,
       v.situacao, v.motivo_valor
FROM silver.valor_item v
JOIN silver.item_medicao i ON i.item_id = v.item_id
JOIN silver.medicao m ON m.medicao_id = i.medicao_id
JOIN gold.dim_medicao dm ON dm.medicao_id_origem = m.medicao_id
JOIN gold.dim_item di ON di.obra_key = dm.obra_key AND di.codigo = i.codigo;
GO
-- databuild migration: 016_nome_generico_obra
-- Atualiza apenas o rótulo gerado pelo pipeline para o estudo de caso.
-- Os valores, fórmulas e identificadores de origem permanecem intactos.

UPDATE bronze.obras_raw
SET nome = N'Obra de assentamento de piso'
WHERE obra_id = N'OBRA-1';

UPDATE silver.obra
SET nome = N'Obra de assentamento de piso'
WHERE obra_codigo = N'OBRA-1';

UPDATE gold.dim_obra
SET nome = N'Obra de assentamento de piso'
WHERE obra_codigo = N'OBRA-1';
