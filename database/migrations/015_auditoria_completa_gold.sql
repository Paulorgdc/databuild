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
