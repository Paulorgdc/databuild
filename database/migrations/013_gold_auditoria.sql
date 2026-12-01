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
