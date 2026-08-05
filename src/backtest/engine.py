"""
Task 24: Backtesting Module (Módulo de Backtesting)

Motor de simulação histórica para validar a estratégia barra por barra,
calculando P&L real e eficácia da proteção.
"""

import json
import csv
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field, asdict
from pathlib import Path
import logging

from src.strategy.entry_engine import (
    EntryTriggerEngine,
    BBData,
    KlineStats,
    EntrySignal,
    OpenPosition,
)

logger = logging.getLogger(__name__)


@dataclass
class TradeResult:
    """Resultado de um trade individual."""
    symbol: str
    entry_time: datetime
    exit_time: datetime
    entry_price: float
    exit_price: float
    position_size: float
    pnl_pct: float
    pnl_value: float
    exit_reason: str  # STOP_LOSS, TAKE_PROFIT, LIQUIDATION, SIGNAL_LOST
    multiplier: int
    timeframe_confirmed: str
    circuit_breaker_blocked: bool = False


@dataclass
class BlockedOrder:
    """Ordem bloqueada pelo Circuit Breaker."""
    symbol: str
    timestamp: datetime
    current_price: float
    avg_max_variation: float
    simulated_adverse_price: float
    liquidation_price: float
    would_have_liquidated: bool


@dataclass
class DailySummary:
    """Resumo diário de performance."""
    date: str
    symbol: str
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    blocked_orders: int = 0
    total_pnl: float = 0.0
    max_drawdown: float = 0.0


@dataclass
class BacktestResult:
    """Resultado completo do backtest."""
    start_date: datetime
    end_date: datetime
    symbol: str
    initial_capital: float
    final_capital: float
    total_pnl: float
    total_pnl_pct: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    max_drawdown: float
    max_drawdown_pct: float
    sharpe_ratio: float
    trades: List[TradeResult] = field(default_factory=list)
    blocked_orders: List[BlockedOrder] = field(default_factory=list)
    daily_summaries: List[DailySummary] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Converte o resultado para dicionário."""
        return {
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "symbol": self.symbol,
            "initial_capital": self.initial_capital,
            "final_capital": self.final_capital,
            "total_pnl": self.total_pnl,
            "total_pnl_pct": self.total_pnl_pct,
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "win_rate": self.win_rate,
            "max_drawdown": self.max_drawdown,
            "max_drawdown_pct": self.max_drawdown_pct,
            "sharpe_ratio": self.sharpe_ratio,
            "trades": [asdict(t) for t in self.trades],
            "blocked_orders": [asdict(o) for o in self.blocked_orders],
            "daily_summaries": [asdict(d) for d in self.daily_summaries],
        }
    
    def to_json(self, filepath: str):
        """Exporta resultados para JSON."""
        with open(filepath, 'w') as f:
            json.dump(self.to_dict(), f, indent=2, default=str)
        logger.info(f"Backtest results exported to {filepath}")
    
    def to_csv(self, filepath: str):
        """Exporta resumo diário para CSV."""
        if not self.daily_summaries:
            logger.warning("No daily summaries to export")
            return
        
        with open(filepath, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=asdict(self.daily_summaries[0]).keys())
            writer.writeheader()
            for summary in self.daily_summaries:
                writer.writerow(asdict(summary))
        
        logger.info(f"Daily summaries exported to {filepath}")


class BacktestEngine:
    """
    Motor de Backtesting para a estratégia L-Score.
    
    Carrega dados históricos, aplica regras de entrada da Task 23,
    simula execução de ordens e calcula métricas de performance.
    """
    
    def __init__(
        self,
        base_entry_value: float = 100.0,
        leverage: float = 10.0,
        stop_loss_pct: float = 0.02,
        take_profit_pct: float = 0.05,
        initial_capital: float = 10000.0,
    ):
        """
        Inicializa o BacktestEngine.
        
        Args:
            base_entry_value: Valor base para entrada.
            leverage: Alavancagem utilizada.
            stop_loss_pct: Percentual de stop loss.
            take_profit_pct: Percentual de take profit.
            initial_capital: Capital inicial para o backtest.
        """
        self.base_entry_value = base_entry_value
        self.leverage = leverage
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        self.initial_capital = initial_capital
        
        # Engine de entrada
        self.entry_engine = EntryTriggerEngine(
            base_entry_value=base_entry_value,
            leverage=leverage,
            reevaluation_interval_minutes=15,
        )
        
        # Dados carregados
        self.klines_data: List[Dict[str, Any]] = []
        self.bb_data: Dict[str, Dict[str, BBData]] = {}  # symbol -> timeframe -> BBData
        self.stats_data: Dict[str, Dict[str, KlineStats]] = {}  # symbol -> timeframe -> KlineStats
        
        # Resultados
        self.trades: List[TradeResult] = []
        self.blocked_orders: List[BlockedOrder] = []
        self.current_capital = initial_capital
        self.peak_capital = initial_capital
        self.max_drawdown = 0.0
        
        logger.info(
            f"BacktestEngine initialized: capital={initial_capital}, "
            f"base_value={base_entry_value}, leverage={leverage}"
        )
    
    def load_klines_data(
        self,
        symbol: str,
        klines: List[Dict[str, Any]],
    ) -> int:
        """
        Carrega dados de Klines para o backtest.
        
        Args:
            symbol: Símbolo do ativo.
            klines: Lista de dicionários com dados de klines.
            
        Returns:
            Número de barras carregadas.
        """
        self.klines_data = sorted(klines, key=lambda x: x.get('open_time', 0))
        logger.info(f"Loaded {len(self.klines_data)} klines for {symbol}")
        return len(self.klines_data)
    
    def load_bb_data(
        self,
        symbol: str,
        bb_records: List[Dict[str, Any]],
    ) -> int:
        """
        Carrega dados de Bollinger Bands.
        
        Args:
            symbol: Símbolo do ativo.
            bb_records: Lista de registros de BB.
            
        Returns:
            Número de registros carregados.
        """
        if symbol not in self.bb_data:
            self.bb_data[symbol] = {}
        
        count = 0
        for record in bb_records:
            tf = record.get('timeframe', '1h')
            try:
                timestamp = record.get('timestamp')
                if isinstance(timestamp, str):
                    timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                
                bb_data = BBData(
                    symbol=symbol,
                    timeframe=tf,
                    timestamp=timestamp,
                    bb_upper=record.get('bb_upper', 0.0),
                    bb_middle=record.get('bb_middle', 0.0),
                    bb_lower=record.get('bb_lower', 0.0),
                    current_price=record.get('close', 0.0),
                )
                
                if tf not in self.bb_data[symbol]:
                    self.bb_data[symbol][tf] = bb_data
                else:
                    # Atualiza para o timestamp mais recente
                    if timestamp > self.bb_data[symbol][tf].timestamp:
                        self.bb_data[symbol][tf] = bb_data
                
                count += 1
            except Exception as e:
                logger.warning(f"Error loading BB record: {e}")
        
        logger.info(f"Loaded {count} BB records for {symbol}")
        return count
    
    def load_stats_data(
        self,
        symbol: str,
        stats_records: List[Dict[str, Any]],
    ) -> int:
        """
        Carrega estatísticas (Média Maluca).
        
        Args:
            symbol: Símbolo do ativo.
            stats_records: Lista de registros de estatísticas.
            
        Returns:
            Número de registros carregados.
        """
        if symbol not in self.stats_data:
            self.stats_data[symbol] = {}
        
        count = 0
        for record in stats_records:
            tf = record.get('timeframe', '1h')
            try:
                stats = KlineStats(
                    symbol=symbol,
                    timeframe=tf,
                    all_avg_price=record.get('all_avg_price', 0.0),
                    all_max_variation=record.get('all_max_variation', 0.0),
                    all_min_variation=record.get('all_min_variation', 0.0),
                    half_avg_price=record.get('half_avg_price', 0.0),
                    half_max_variation=record.get('half_max_variation', 0.0),
                    half_min_variation=record.get('half_min_variation', 0.0),
                    quarter_avg_price=record.get('quarter_avg_price', 0.0),
                    quarter_max_variation=record.get('quarter_max_variation', 0.0),
                    quarter_min_variation=record.get('quarter_min_variation', 0.0),
                )
                
                self.stats_data[symbol][tf] = stats
                count += 1
            except Exception as e:
                logger.warning(f"Error loading stats record: {e}")
        
        # Atualiza cache do entry engine
        for tf, stats in self.stats_data[symbol].items():
            self.entry_engine.update_stats_cache(stats)
        
        logger.info(f"Loaded {count} stats records for {symbol}")
        return count
    
    def _get_bb_data_for_timestamp(
        self,
        symbol: str,
        timestamp: datetime,
        kline: Dict[str, Any]
    ) -> Dict[str, BBData]:
        """
        Obtém dados de BB atualizados para um timestamp específico.
        
        No backtest real, isso viria dos dados históricos.
        Para simplificação, usamos os dados carregados.
        """
        bb_current = {}
        
        timeframes = ["5m", "15m", "45m", "1h", "4h", "12h", "1d"]
        
        for tf in timeframes:
            if symbol in self.bb_data and tf in self.bb_data[symbol]:
                # Cria uma cópia com o preço atual do kline
                bb = self.bb_data[symbol][tf]
                bb_current[tf] = BBData(
                    symbol=symbol,
                    timeframe=tf,
                    timestamp=timestamp,
                    bb_upper=bb.bb_upper,
                    bb_middle=bb.bb_middle,
                    bb_lower=bb.bb_lower,
                    current_price=kline.get('close', bb.current_price),
                )
        
        return bb_current
    
    def _run_bar_iteration(
        self,
        kline: Dict[str, Any],
        symbol: str
    ) -> Optional[EntrySignal]:
        """
        Processa uma única barra no backtest.
        
        Args:
            kline: Dados da barra atual.
            symbol: Símbolo do ativo.
            
        Returns:
            EntrySignal se gerado, None caso contrário.
        """
        timestamp = kline.get('open_time')
        if isinstance(timestamp, (int, float)):
            timestamp = datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc)
        elif isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
        
        current_price = kline.get('close', 0.0)
        
        # Atualiza dados de BB com preço atual
        bb_current = self._get_bb_data_for_timestamp(symbol, timestamp, kline)
        
        if not bb_current:
            return None
        
        # Verifica posições abertas para SL/TP
        if symbol in self.entry_engine.open_positions:
            result = self.entry_engine.check_stop_loss_take_profit(symbol, current_price)
            if result:
                trade = TradeResult(
                    symbol=symbol,
                    entry_time=self.entry_engine.open_positions[symbol].entry_time if symbol in self.entry_engine.open_positions else timestamp,
                    exit_time=timestamp,
                    entry_price=result['entry_price'],
                    exit_price=result['exit_price'],
                    position_size=result['position_size'],
                    pnl_pct=result['pnl_pct'],
                    pnl_value=result['pnl_value'],
                    exit_reason=result['reason'],
                    multiplier=self.entry_engine.open_positions[symbol].multiplier if symbol in self.entry_engine.open_positions else 1,
                    timeframe_confirmed=self.entry_engine.open_positions[symbol].timeframe_confirmed if symbol in self.entry_engine.open_positions else '',
                )
                self.trades.append(trade)
                self.current_capital += result['pnl_value']
                
                # Atualiza drawdown
                if self.current_capital > self.peak_capital:
                    self.peak_capital = self.current_capital
                
                drawdown = self.peak_capital - self.current_capital
                if drawdown > self.max_drawdown:
                    self.max_drawdown = drawdown
        
        # Avalia sinal de entrada
        signal = self.entry_engine.evaluate_entry_signal(
            symbol=symbol,
            bb_data=bb_current,
            base_value=self.base_entry_value,
        )
        
        if signal and signal.circuit_breaker_passed:
            # Registra ordem bloqueada se circuit breaker falhou
            pass
        elif signal and not signal.circuit_breaker_passed:
            # Registra ordem bloqueada
            blocked = BlockedOrder(
                symbol=symbol,
                timestamp=timestamp,
                current_price=signal.current_price,
                avg_max_variation=self.entry_engine.get_avg_max_variation(symbol),
                simulated_adverse_price=signal.current_price - self.entry_engine.get_avg_max_variation(symbol),
                liquidation_price=self.entry_engine.calculate_liquidation_price(
                    signal.current_price, "LONG", self.leverage
                ),
                would_have_liquidated=True,
            )
            self.blocked_orders.append(blocked)
            return None
        
        if signal and signal.circuit_breaker_passed:
            # Abre posição
            position = self.entry_engine.open_position(
                signal=signal,
                stop_loss_pct=self.stop_loss_pct,
                take_profit_pct=self.take_profit_pct,
            )
            
            if position:
                # Deduz do capital
                self.current_capital -= position.position_size
        
        return signal
    
    def run_backtest(
        self,
        symbol: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> BacktestResult:
        """
        Executa o backtest completo.
        
        Args:
            symbol: Símbolo do ativo.
            start_date: Data de início (opcional).
            end_date: Data de fim (opcional).
            
        Returns:
            BacktestResult com todos os resultados.
        """
        logger.info(f"Starting backtest for {symbol}")
        
        if not self.klines_data:
            raise ValueError("No klines data loaded. Call load_klines_data first.")
        
        # Filtra por datas se especificado
        klines_to_process = self.klines_data
        
        if start_date:
            klines_to_process = [
                k for k in klines_to_process
                if self._get_kline_datetime(k) >= start_date
            ]
        
        if end_date:
            klines_to_process = [
                k for k in klines_to_process
                if self._get_kline_datetime(k) <= end_date
            ]
        
        # Itera barra por barra
        for kline in klines_to_process:
            self._run_bar_iteration(kline, symbol)
        
        # Fecha todas as posições abertas no final
        for symbol_open in list(self.entry_engine.open_positions.keys()):
            last_price = self.klines_data[-1].get('close', 0.0) if self.klines_data else 0.0
            result = self.entry_engine.close_position(symbol_open, last_price, "BACKTEST_END")
            if result:
                trade = TradeResult(
                    symbol=symbol_open,
                    entry_time=self.entry_engine.open_positions[symbol_open].entry_time if symbol_open in self.entry_engine.open_positions else datetime.now(timezone.utc),
                    exit_time=self._get_kline_datetime(self.klines_data[-1]) if self.klines_data else datetime.now(timezone.utc),
                    entry_price=result['entry_price'],
                    exit_price=result['exit_price'],
                    position_size=result['position_size'],
                    pnl_pct=result['pnl_pct'],
                    pnl_value=result['pnl_value'],
                    exit_reason=result['reason'],
                    multiplier=1,
                    timeframe_confirmed='',
                )
                self.trades.append(trade)
                self.current_capital += result['pnl_value']
        
        # Calcula métricas
        result = self._calculate_metrics(
            symbol=symbol,
            start_date=self._get_kline_datetime(self.klines_data[0]) if self.klines_data else datetime.now(timezone.utc),
            end_date=self._get_kline_datetime(self.klines_data[-1]) if self.klines_data else datetime.now(timezone.utc),
        )
        
        logger.info(
            f"Backtest completed: Total PnL={result.total_pnl:.2f}, "
            f"Win Rate={result.win_rate:.2%}, Sharpe={result.sharpe_ratio:.2f}"
        )
        
        return result
    
    def _get_kline_datetime(self, kline: Dict[str, Any]) -> datetime:
        """Extrai datetime de um kline."""
        timestamp = kline.get('open_time', 0)
        if isinstance(timestamp, (int, float)):
            return datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc)
        elif isinstance(timestamp, str):
            return datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
        return datetime.now(timezone.utc)
    
    def _calculate_metrics(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
    ) -> BacktestResult:
        """Calcula todas as métricas de performance."""
        total_pnl = sum(t.pnl_value for t in self.trades)
        winning_trades = [t for t in self.trades if t.pnl_value > 0]
        losing_trades = [t for t in self.trades if t.pnl_value <= 0]
        
        win_rate = len(winning_trades) / len(self.trades) if self.trades else 0.0
        
        final_capital = self.initial_capital + total_pnl
        total_pnl_pct = (final_capital - self.initial_capital) / self.initial_capital * 100
        
        max_drawdown_pct = (self.max_drawdown / self.peak_capital * 100) if self.peak_capital > 0 else 0.0
        
        # Calcula Sharpe Ratio (simplificado)
        if len(self.trades) > 1:
            pnl_values = [t.pnl_value for t in self.trades]
            avg_pnl = sum(pnl_values) / len(pnl_values)
            std_pnl = (sum((x - avg_pnl) ** 2 for x in pnl_values) / len(pnl_values)) ** 0.5
            sharpe_ratio = (avg_pnl / std_pnl) if std_pnl > 0 else 0.0
            # Annualiza (assumindo 252 dias de trading)
            sharpe_ratio *= (252 ** 0.5)
        else:
            sharpe_ratio = 0.0
        
        # Gera resumos diários
        daily_summaries = self._generate_daily_summaries(symbol)
        
        return BacktestResult(
            start_date=start_date,
            end_date=end_date,
            symbol=symbol,
            initial_capital=self.initial_capital,
            final_capital=final_capital,
            total_pnl=total_pnl,
            total_pnl_pct=total_pnl_pct,
            total_trades=len(self.trades),
            winning_trades=len(winning_trades),
            losing_trades=len(losing_trades),
            win_rate=win_rate,
            max_drawdown=self.max_drawdown,
            max_drawdown_pct=max_drawdown_pct,
            sharpe_ratio=sharpe_ratio,
            trades=self.trades,
            blocked_orders=self.blocked_orders,
            daily_summaries=daily_summaries,
        )
    
    def _generate_daily_summaries(self, symbol: str) -> List[DailySummary]:
        """Gera resumos diários de performance."""
        daily_data: Dict[str, DailySummary] = {}
        
        for trade in self.trades:
            date_str = trade.exit_time.strftime('%Y-%m-%d')
            
            if date_str not in daily_data:
                daily_data[date_str] = DailySummary(date=date_str, symbol=symbol)
            
            summary = daily_data[date_str]
            summary.total_trades += 1
            if trade.pnl_value > 0:
                summary.winning_trades += 1
            else:
                summary.losing_trades += 1
            summary.total_pnl += trade.pnl_value
        
        for blocked in self.blocked_orders:
            date_str = blocked.timestamp.strftime('%Y-%m-%d')
            
            if date_str not in daily_data:
                daily_data[date_str] = DailySummary(date=date_str, symbol=symbol)
            
            daily_data[date_str].blocked_orders += 1
        
        return sorted(daily_data.values(), key=lambda x: x.date)
    
    def reset(self):
        """Reseta o engine para um novo backtest."""
        self.entry_engine = EntryTriggerEngine(
            base_entry_value=self.base_entry_value,
            leverage=self.leverage,
            reevaluation_interval_minutes=15,
        )
        self.trades = []
        self.blocked_orders = []
        self.current_capital = self.initial_capital
        self.peak_capital = self.initial_capital
        self.max_drawdown = 0.0
        logger.info("BacktestEngine reset")
