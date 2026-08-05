-- Migration: Add Bollinger Bands columns to all kline tables
-- Executado via asyncpg para adicionar colunas às tabelas existentes

-- Função auxiliar para adicionar colunas se não existirem
DO $$ 
DECLARE 
    tf TEXT;
    timeframes TEXT[] := ARRAY['5m', '15m', '45m', '1h', '4h', '12h', '1d', '2d', '6d'];
BEGIN
    FOREACH tf IN ARRAY timeframes
    LOOP
        EXECUTE format('
            ALTER TABLE klines_%s 
            ADD COLUMN IF NOT EXISTS bb_upper NUMERIC(20, 8),
            ADD COLUMN IF NOT EXISTS bb_middle NUMERIC(20, 8),
            ADD COLUMN IF NOT EXISTS bb_lower NUMERIC(20, 8),
            ADD COLUMN IF NOT EXISTS bb_width NUMERIC(20, 8);
        ', tf);
        
        -- Criar índice para consultas rápidas por banda (opcional, mas útil para filtros)
        EXECUTE format('
            CREATE INDEX IF NOT EXISTS idx_klines_%s_bb_upper ON klines_%s (bb_upper);
        ', tf, tf);
    END LOOP;
END $$;
