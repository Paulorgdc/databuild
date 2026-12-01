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
