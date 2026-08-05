#!/usr/bin/env python3
"""
Scanner de Sinais L-Score

Executa a estratégia L-Score sobre os dados disponíveis no DuckDB
e exibe os sinais de trade encontrados.
"""

import asyncio
import sys
from pathlib import Path

# Adiciona o src ao path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from strategy import LScoreStrategy
from storage.postgres_repo import PostgresRepo
from core.config import settings
from core.logger import setup_logging

async def main():
    # Setup logging
    setup_logging()
    
    print("="*80)
    print("L-SCORE STRATEGY SCANNER")
    print("="*80)
    
    # Initialize connections
    db_path = "market_data.duckdb"
    strategy = LScoreStrategy(db_path=db_path)
    
    # Get active symbols from PostgreSQL
    try:
        repo = PostgresRepo(settings.POSTGRES_DSN)
        await repo.initialize()
        symbols = await repo.get_active_symbols()
        await repo.close()
        
        if not symbols:
            print("Nenhum símbolo ativo encontrado no banco de dados.")
            print("Execute o pipeline completo primeiro (python run.py)")
            return
        
        print(f"Símbolos ativos encontrados: {len(symbols)}")
        print(f"Escaneando estratégias em {db_path}...\n")
        
        # Run scan
        signals = await strategy.scan_market(symbols)
        
        if not signals:
            print("Nenhum sinal encontrado nas condições atuais.")
            return
        
        # Print report
        strategy.print_report(signals)
        
        # Summary
        buy_count = len([s for s in signals if s.recommendation == "BUY"])
        watch_count = len([s for s in signals if s.recommendation == "WATCH"])
        avoid_count = len([s for s in signals if s.recommendation == "AVOID"])
        
        print("\n📊 RESUMO:")
        print(f"   🟢 BUY: {buy_count}")
        print(f"   🟡 WATCH: {watch_count}")
        print(f"   🔴 AVOID: {avoid_count}")
        
    except Exception as e:
        print(f"\n❌ Erro ao executar scanner: {str(e)}")
        print("\nCertifique-se de que:")
        print("1. O pipeline foi executado completamente")
        print("2. O arquivo DuckDB existe em market_data.duckdb")
        print("3. As tabelas de indicadores foram criadas")

if __name__ == "__main__":
    asyncio.run(main())
