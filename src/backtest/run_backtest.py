#!/usr/bin/env python3
"""
Task 24: Backtest Runner Script

Script executável para rodar backtests com argumentos de linha de comando.

Uso:
    python src/backtest/run_backtest.py --symbol BTCUSDT --days 30 --start-date 2024-01-01

Ou:
    python -m src.backtest.run_backtest --symbol ETHUSDT --days 7
    
Métricas calculadas:
    - P&L Total e Percentual
    - Win Rate (% de trades lucrativos)
    - Drawdown Máximo
    - Sharpe Ratio (anualizado)
    - Ordens bloqueadas pelo Circuit Breaker
"""

import argparse
import sys
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import logging

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def parse_args():
    """Parse argumentos da linha de comando."""
    parser = argparse.ArgumentParser(
        description='Run backtest for L-Score Trading Strategy',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  # Rodar backtest para BTCUSDT dos últimos 30 dias
  python run_backtest.py --symbol BTCUSDT --days 30
  
  # Rodar backtest com data específica
  python run_backtest.py --symbol ETHUSDT --start-date 2024-01-01 --end-date 2024-01-31
  
  # Rodar backtest com capital personalizado
  python run_backtest.py --symbol BTCUSDT --days 7 --capital 50000
        """
    )
    
    parser.add_argument(
        '--symbol',
        type=str,
        required=True,
        help='Símbolo do ativo (ex: BTCUSDT, ETHUSDT)'
    )
    
    parser.add_argument(
        '--days',
        type=int,
        default=30,
        help='Número de dias para o backtest (padrão: 30)'
    )
    
    parser.add_argument(
        '--start-date',
        type=str,
        help='Data de início no formato YYYY-MM-DD'
    )
    
    parser.add_argument(
        '--end-date',
        type=str,
        help='Data de fim no formato YYYY-MM-DD'
    )
    
    parser.add_argument(
        '--capital',
        type=float,
        default=10000.0,
        help='Capital inicial para o backtest (padrão: 10000)'
    )
    
    parser.add_argument(
        '--base-value',
        type=float,
        default=100.0,
        help='Valor base por entrada (padrão: 100)'
    )
    
    parser.add_argument(
        '--leverage',
        type=float,
        default=10.0,
        help='Alavancagem utilizada (padrão: 10)'
    )
    
    parser.add_argument(
        '--stop-loss',
        type=float,
        default=0.02,
        help='Percentual de Stop Loss (padrão: 0.02 = 2%%)'
    )
    
    parser.add_argument(
        '--take-profit',
        type=float,
        default=0.05,
        help='Percentual de Take Profit (padrão: 0.05 = 5%%)'
    )
    
    parser.add_argument(
        '--output-dir',
        type=str,
        default='./backtest_results',
        help='Diretório para salvar resultados (padrão: ./backtest_results)'
    )
    
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Habilitar logs detalhados'
    )
    
    return parser.parse_args()


def load_sample_data(symbol: str, days: int):
    """
    Carrega dados de exemplo para demonstração.
    
    Em produção, isso viria do DuckDB/PostgreSQL.
    """
    logger.info(f"Loading sample data for {symbol} ({days} days)")
    
    # Gerar dados simulados para demonstração
    import random
    
    base_price = 50000 if 'BTC' in symbol else 3000 if 'ETH' in symbol else 100
    
    klines = []
    bb_records = []
    stats_records = []
    
    start_date = datetime.now(timezone.utc) - timedelta(days=days)
    
    # Gerar klines (1h timeframe para exemplo)
    current_time = start_date
    current_price = base_price
    
    for i in range(days * 24):  # 24 barras por dia (1h)
        open_time = int(current_time.timestamp() * 1000)
        
        # Simular movimento de preço
        change_pct = random.uniform(-0.02, 0.02)
        close_price = current_price * (1 + change_pct)
        high_price = max(current_price, close_price) * (1 + random.uniform(0, 0.01))
        low_price = min(current_price, close_price) * (1 - random.uniform(0, 0.01))
        
        kline = {
            'open_time': open_time,
            'symbol': symbol,
            'open': current_price,
            'high': high_price,
            'low': low_price,
            'close': close_price,
            'volume': random.uniform(100, 1000),
        }
        klines.append(kline)
        
        # Simular BB data para múltiplos timeframes
        for tf in ['5m', '15m', '45m', '1h', '4h', '12h', '1d']:
            bb_upper = close_price * (1 + random.uniform(0.01, 0.05))
            bb_middle = close_price
            bb_lower = close_price * (1 - random.uniform(0.01, 0.05))
            
            bb_record = {
                'symbol': symbol,
                'timeframe': tf,
                'timestamp': current_time.isoformat(),
                'bb_upper': bb_upper,
                'bb_middle': bb_middle,
                'bb_lower': bb_lower,
                'close': close_price,
            }
            bb_records.append(bb_record)
        
        current_price = close_price
        current_time += timedelta(hours=1)
    
    # Simular estatísticas
    for tf in ['5m', '15m', '45m', '1h', '4h', '12h', '1d']:
        stats_record = {
            'symbol': symbol,
            'timeframe': tf,
            'all_avg_price': base_price,
            'all_max_variation': base_price * 0.05,  # 5% variação máxima
            'all_min_variation': base_price * 0.01,  # 1% variação mínima
            'half_avg_price': base_price * 1.01,
            'half_max_variation': base_price * 0.04,
            'half_min_variation': base_price * 0.01,
            'quarter_avg_price': base_price * 1.02,
            'quarter_max_variation': base_price * 0.03,
            'quarter_min_variation': base_price * 0.01,
        }
        stats_records.append(stats_record)
    
    logger.info(f"Generated {len(klines)} klines, {len(bb_records)} BB records, {len(stats_records)} stats records")
    
    return klines, bb_records, stats_records


def run_backtest(args):
    """Executa o backtest com os argumentos fornecidos."""
    from src.backtest.engine import BacktestEngine
    
    # Parse datas
    start_date = None
    end_date = None
    
    if args.start_date:
        start_date = datetime.strptime(args.start_date, '%Y-%m-%d').replace(tzinfo=timezone.utc)
    
    if args.end_date:
        end_date = datetime.strptime(args.end_date, '%Y-%m-%d').replace(tzinfo=timezone.utc)
    elif args.start_date:
        # Se só tem start_date, usa days para calcular end_date
        start_date = datetime.strptime(args.start_date, '%Y-%m-%d').replace(tzinfo=timezone.utc)
        end_date = start_date + timedelta(days=args.days)
    elif not args.start_date and not args.end_date:
        # Usa days a partir de hoje
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=args.days)
    
    logger.info(f"Backtest period: {start_date} to {end_date}")
    
    # Carregar dados
    klines, bb_records, stats_records = load_sample_data(args.symbol, args.days)
    
    # Inicializar engine
    engine = BacktestEngine(
        base_entry_value=args.base_value,
        leverage=args.leverage,
        stop_loss_pct=args.stop_loss,
        take_profit_pct=args.take_profit,
        initial_capital=args.capital,
    )
    
    # Carregar dados no engine
    engine.load_klines_data(args.symbol, klines)
    engine.load_bb_data(args.symbol, bb_records)
    engine.load_stats_data(args.symbol, stats_records)
    
    # Executar backtest
    result = engine.run_backtest(
        symbol=args.symbol,
        start_date=start_date,
        end_date=end_date,
    )
    
    # Criar diretório de saída
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Salvar resultados
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    # JSON detalhado
    json_path = output_dir / f"{args.symbol}_backtest_{timestamp}.json"
    result.to_json(str(json_path))
    
    # CSV resumo diário
    csv_path = output_dir / f"{args.symbol}_daily_{timestamp}.csv"
    result.to_csv(str(csv_path))
    
    # Imprimir resumo
    print("\n" + "=" * 60)
    print(f"BACKTEST RESULTS - {args.symbol}")
    print("=" * 60)
    print(f"Period:          {result.start_date.strftime('%Y-%m-%d')} to {result.end_date.strftime('%Y-%m-%d')}")
    print(f"Initial Capital: ${result.initial_capital:,.2f}")
    print(f"Final Capital:   ${result.final_capital:,.2f}")
    print(f"Total PnL:       ${result.total_pnl:,.2f} ({result.total_pnl_pct:.2f}%)")
    print("-" * 60)
    print(f"Total Trades:    {result.total_trades}")
    print(f"Winning Trades:  {result.winning_trades}")
    print(f"Losing Trades:   {result.losing_trades}")
    print(f"Win Rate:        {result.win_rate:.2%}")
    print(f"Max Drawdown:    ${result.max_drawdown:,.2f} ({result.max_drawdown_pct:.2f}%)")
    print(f"Sharpe Ratio:    {result.sharpe_ratio:.2f}")
    print("-" * 60)
    print(f"Blocked Orders:  {len(result.blocked_orders)}")
    print("=" * 60)
    print(f"\nResults saved to:")
    print(f"  JSON: {json_path}")
    print(f"  CSV:  {csv_path}")
    print("=" * 60 + "\n")
    
    return result


def main():
    """Função principal."""
    args = parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    try:
        result = run_backtest(args)
        sys.exit(0)
    except Exception as e:
        logger.error(f"Backtest failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
