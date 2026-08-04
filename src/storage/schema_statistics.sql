-- Tabela para armazenar estatísticas históricas de Klines (Média, Máx, Min)
-- Calculado em 3 janelas: Total (K), Metade (K/2) e Quarto (K/4)

CREATE TABLE IF NOT EXISTS kline_statistics (
    symbol VARCHAR(20) NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    
    -- Janela Completa (All / K)
    all_count BIGINT,
    all_avg_price NUMERIC(30, 10),
    all_max_variation NUMERIC(30, 10),
    all_min_variation NUMERIC(30, 10),
    
    -- Janela Metade (K/2)
    half_count BIGINT,
    half_avg_price NUMERIC(30, 10),
    half_max_variation NUMERIC(30, 10),
    half_min_variation NUMERIC(30, 10),
    
    -- Janela Quarto (K/4)
    quarter_count BIGINT,
    quarter_avg_price NUMERIC(30, 10),
    quarter_max_variation NUMERIC(30, 10),
    quarter_min_variation NUMERIC(30, 10),
    
    calculated_at TIMESTAMPTZ DEFAULT NOW(),
    
    PRIMARY KEY (symbol, timeframe)
);

-- Índice para consultas rápidas por timeframe
CREATE INDEX IF NOT EXISTS idx_kline_stats_timeframe ON kline_statistics(timeframe);
CREATE INDEX IF NOT EXISTS idx_kline_stats_symbol ON kline_statistics(symbol);

COMMENT ON TABLE kline_statistics IS 'Estatísticas históricas de preço (Média, Variação Máx/Mín) calculadas em janelas K, K/2 e K/4.';
COMMENT ON COLUMN kline_statistics.all_max_variation IS 'Diferença entre o maior High e o menor Low na janela completa.';
COMMENT ON COLUMN kline_statistics.all_min_variation IS 'Diferença entre o menor High e o maior Low (ou variação interna mínima) na janela completa.';
