# Backtest Guide - L-Score Trading Strategy

## Visão Geral

Este guia explica como utilizar o módulo de backtesting para validar a estratégia L-Score com dados históricos.

## Como Rodar o Script de Backtest

### Comando Básico

```bash
python src/backtest/run_backtest.py --symbol BTCUSDT --days 30
```

### Parâmetros Disponíveis

| Parâmetro | Descrição | Padrão | Obrigatório |
|-----------|-----------|--------|-------------|
| `--symbol` | Símbolo do ativo (ex: BTCUSDT) | - | ✅ Sim |
| `--days` | Número de dias para analisar | 30 | ❌ Não |
| `--start-date` | Data de início (YYYY-MM-DD) | Hoje - days | ❌ Não |
| `--end-date` | Data de fim (YYYY-MM-DD) | Hoje | ❌ Não |
| `--capital` | Capital inicial | 10000 | ❌ Não |
| `--base-value` | Valor base por entrada | 100 | ❌ Não |
| `--leverage` | Alavancagem utilizada | 10 | ❌ Não |
| `--stop-loss` | Stop Loss percentual | 0.02 (2%) | ❌ Não |
| `--take-profit` | Take Profit percentual | 0.05 (5%) | ❌ Não |
| `--output-dir` | Diretório de saída | ./backtest_results | ❌ Não |
| `--verbose` | Logs detalhados | False | ❌ Não |

## Exemplos de Comandos

### 1. Backtest Simples (últimos 30 dias)

```bash
python src/backtest/run_backtest.py --symbol BTCUSDT
```

### 2. Backtest com Período Específico

```bash
python src/backtest/run_backtest.py --symbol ETHUSDT \
    --start-date 2024-01-01 \
    --end-date 2024-01-31
```

### 3. Backtest com Capital Personalizado

```bash
python src/backtest/run_backtest.py --symbol BTCUSDT \
    --days 60 \
    --capital 50000 \
    --base-value 500
```

### 4. Backtest com Alavancagem e Stops Ajustados

```bash
python src/backtest/run_backtest.py --symbol SOLUSDT \
    --days 14 \
    --leverage 5 \
    --stop-loss 0.03 \
    --take-profit 0.08
```

### 5. Backtest com Logs Detalhados

```bash
python src/backtest/run_backtest.py --symbol BTCUSDT --days 7 --verbose
```

## Explicação Detalhada das Métricas de Saída

### Métricas Principais

#### 1. Capital

- **Initial Capital**: Capital no início do backtest
- **Final Capital**: Capital ao final do backtest
- **Total PnL**: Lucro/Prejuízo absoluto ($$$)
- **Total PnL %**: Lucro/Prejuízo percentual (%)

```
Initial Capital: $10,000.00
Final Capital:   $12,500.00
Total PnL:       $2,500.00 (25.00%)
```

#### 2. Trades

- **Total Trades**: Número total de operações realizadas
- **Winning Trades**: Operações lucrativas
- **Losing Trades**: Operações com prejuízo
- **Win Rate**: Porcentagem de acertos

```
Total Trades:    45
Winning Trades:  28
Losing Trades:   17
Win Rate:        62.22%
```

#### 3. Risco

- **Max Drawdown**: Maior queda consecutiva do capital ($)
- **Max Drawdown %**: Maior queda consecutiva em porcentagem
- **Sharpe Ratio**: Medida de retorno ajustado ao risco

```
Max Drawdown:    $1,200.00 (12.00%)
Sharpe Ratio:    1.85
```

#### 4. Circuit Breaker

- **Blocked Orders**: Ordens bloqueadas pelo Circuit Breaker

```
Blocked Orders:  8
```

### Interpretação dos Resultados

#### Sharpe Ratio

| Valor | Interpretação |
|-------|---------------|
| < 0 | Estratégia com retorno negativo |
| 0 - 1 | Retorno abaixo do risco assumido |
| 1 - 2 | Bom desempenho |
| 2 - 3 | Excelente desempenho |
| > 3 | Desempenho excepcional (cuidado com overfitting) |

#### Win Rate

| Valor | Interpretação |
|-------|---------------|
| < 40% | Baixa taxa de acerto |
| 40% - 55% | Taxa mediana |
| 55% - 65% | Boa taxa de acerto |
| > 65% | Excelente (verificar se não há viés) |

#### Max Drawdown

| Valor | Interpretação |
|-------|---------------|
| < 10% | Baixo risco |
| 10% - 20% | Risco moderado |
| 20% - 30% | Alto risco |
| > 30% | Risco muito alto (revisar estratégia) |

## Arquivos de Saída

### 1. JSON Detalhado (`{symbol}_backtest_{timestamp}.json`)

Contém informações completas sobre cada trade:

```json
{
  "start_date": "2024-01-01T00:00:00+00:00",
  "end_date": "2024-01-31T23:59:59+00:00",
  "symbol": "BTCUSDT",
  "initial_capital": 10000.0,
  "final_capital": 12500.0,
  "total_pnl": 2500.0,
  "total_trades": 45,
  "win_rate": 0.6222,
  "trades": [
    {
      "symbol": "BTCUSDT",
      "entry_time": "2024-01-05T14:00:00+00:00",
      "exit_time": "2024-01-05T18:00:00+00:00",
      "entry_price": 45000.0,
      "exit_price": 46500.0,
      "position_size": 200.0,
      "pnl_pct": 3.33,
      "pnl_value": 6.66,
      "exit_reason": "TAKE_PROFIT",
      "multiplier": 2,
      "timeframe_confirmed": "4h"
    }
  ],
  "blocked_orders": [
    {
      "symbol": "BTCUSDT",
      "timestamp": "2024-01-10T08:00:00+00:00",
      "current_price": 47000.0,
      "avg_max_variation": 2500.0,
      "simulated_adverse_price": 44500.0,
      "liquidation_price": 42300.0,
      "would_have_liquidated": false
    }
  ]
}
```

### 2. CSV Diário (`{symbol}_daily_{timestamp}.csv`)

Resumo das operações por dia:

```csv
date,symbol,total_trades,winning_trades,losing_trades,blocked_orders,total_pnl,max_drawdown
2024-01-05,BTCUSDT,3,2,1,0,150.0,0.0
2024-01-06,BTCUSDT,5,3,2,1,-50.0,75.0
2024-01-07,BTCUSDT,2,2,0,0,200.0,0.0
```

## Integração com Dados Reais

### Carregando Dados do PostgreSQL

Para usar dados reais do banco de dados, modifique o script ou crie um wrapper:

```python
from src.backtest.engine import BacktestEngine
from src.storage.postgres_repo import PostgresRepo

# Conectar ao banco
repo = PostgresRepo()

# Inicializar engine
engine = BacktestEngine(
    base_entry_value=100,
    leverage=10,
    initial_capital=10000
)

# Carregar dados reais
klines = await repo.fetch_klines('BTCUSDT', '1h', start_date, end_date)
bb_data = await repo.fetch_bb_data('BTCUSDT', start_date, end_date)
stats = await repo.fetch_stats('BTCUSDT')

engine.load_klines_data('BTCUSDT', klines)
engine.load_bb_data('BTCUSDT', bb_data)
engine.load_stats_data('BTCUSDT', stats)

# Executar backtest
result = engine.run_backtest('BTCUSDT', start_date, end_date)
result.to_json('./results/btc_backtest.json')
```

## Dicas para Análise de Resultados

### 1. Compare Diferentes Períodos

Rode backtests para períodos distintos para verificar consistência:

```bash
# Primeiro semestre
python run_backtest.py --symbol BTCUSDT --start-date 2024-01-01 --end-date 2024-06-30

# Segundo semestre
python run_backtest.py --symbol BTCUSDT --start-date 2024-07-01 --end-date 2024-12-31
```

### 2. Teste Diferentes Símbolos

```bash
for symbol in BTCUSDT ETHUSDT BNBUSDT SOLUSDT; do
    python run_backtest.py --symbol $symbol --days 30
done
```

### 3. Otimize Parâmetros

Teste diferentes valores de stop loss e take profit:

```bash
# Stop Loss mais apertado
python run_backtest.py --symbol BTCUSDT --stop-loss 0.01

# Take Profit mais agressivo
python run_backtest.py --symbol BTCUSDT --take-profit 0.10
```

### 4. Analise Ordens Bloqueadas

Verifique quantas ordens foram bloqueadas pelo Circuit Breaker e se isso foi benéfico:

```python
import json

with open('./backtest_results/BTCUSDT_backtest_xxx.json') as f:
    data = json.load(f)

print(f"Ordens bloqueadas: {len(data['blocked_orders'])}")
print(f"Trades realizados: {len(data['trades'])}")

# Analisar se ordens bloqueadas teriam sido ruins
for order in data['blocked_orders']:
    print(f"{order['timestamp']}: Price={order['current_price']}, "
          f"Liquidation={order['liquidation_price']}")
```

## Troubleshooting

### Erro: No klines data loaded

Certifique-se de carregar os dados antes de executar o backtest:

```python
engine.load_klines_data(symbol, klines)  # Chame antes de run_backtest()
```

### Erro: Date format invalid

Use o formato YYYY-MM-DD:

```bash
# Correto
--start-date 2024-01-15

# Errado
--start-date 15/01/2024
```

### Erro: Memory error (dados grandes)

Reduza o período ou use amostragem:

```bash
python run_backtest.py --symbol BTCUSDT --days 7
```

## Próximos Passos

1. **Valide em Múltiplos Ativos**: Teste a estratégia em diferentes criptomoedas
2. **Compare com Buy & Hold**: Verifique se a estratégia supera HODL
3. **Forward Testing**: Execute em tempo real com paper trading
4. **Otimização**: Ajuste parâmetros baseado nos resultados

---

**Veja também:**
- [INSTALL.md](./INSTALL.md) - Guia de instalação
- [RELEASE_NOTES.md](./RELEASE_NOTES.md) - Notas de versão
- [README.md](./README.md) - Visão geral do projeto
