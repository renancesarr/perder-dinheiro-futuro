"""
Task 23: Advanced Entry Trigger Engine (Gatilho de Entrada Avançado)

Implementa a lógica complexa de entrada baseada em:
- Cascata de timeframes
- Multiplicadores de posição
- Proteção contra liquidação (Circuit Breaker)
"""

from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from enum import Enum

from src.core.logger import get_logger
from src.strategy.models import SignalSymbol
from src.strategy.config import StrategyConfig

logger = get_logger(__name__)


class TimeframeMinutes(Enum):
    """Mapeamento de timeframes para minutos."""
    TF_5M = 5
    TF_15M = 15
    TF_45M = 45
    TF_1H = 60
    TF_4H = 240
    TF_12H = 720
    TF_1D = 1440
    TF_2D = 2880
    TF_6D = 8640


# Sequência de timeframes em ordem crescente
TIMEFRAME_SEQUENCE = ["5m", "15m", "45m", "1h", "4h", "12h", "1d"]

# Mapeamento de timeframe para minutos
TIMEFRAME_TO_MINUTES: Dict[str, int] = {
    "5m": 5,
    "15m": 15,
    "45m": 45,
    "1h": 60,
    "4h": 240,
    "12h": 720,
    "1d": 1440,
    "2d": 2880,
    "6d": 8640,
}

# Multiplicadores de entrada por timeframe confirmado
ENTRY_MULTIPLIERS: Dict[str, int] = {
    "1h": 1,   # Base
    "4h": 2,
    "12h": 3,
    "1d": 4,
}

# Timeframes base que devem estar OK simultaneamente para sinal válido
BASE_TIMEFRAMES_REQUIRED = ["5m", "15m", "45m"]


class KlineStats(BaseModel):
    """Estatísticas de Kline para um símbolo e timeframe."""
    symbol: str
    timeframe: str
    all_avg_price: float = 0.0
    all_max_variation: float = 0.0
    all_min_variation: float = 0.0
    half_avg_price: float = 0.0
    half_max_variation: float = 0.0
    half_min_variation: float = 0.0
    quarter_avg_price: float = 0.0
    quarter_max_variation: float = 0.0
    quarter_min_variation: float = 0.0


class BBData(BaseModel):
    """Dados de Bollinger Bands para um símbolo e timeframe."""
    symbol: str
    timeframe: str
    timestamp: datetime
    bb_upper: float
    bb_middle: float
    bb_lower: float
    current_price: float


class OpenPosition(BaseModel):
    """Representa uma posição aberta."""
    symbol: str
    entry_time: datetime
    entry_price: float
    position_size: float  # Valor da entrada
    leverage: float = 10.0
    timeframe_confirmed: str  # Timeframe que gerou o sinal
    multiplier: int
    liquidation_price: float
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    last_reevaluation: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EntrySignal(BaseModel):
    """Sinal de entrada gerado pelo engine."""
    symbol: str
    timestamp: datetime
    confirmed_timeframe: str  # Timeframe mais alto confirmado (1h, 4h, 12h, 1d)
    multiplier: int
    base_value: float
    entry_value: float
    current_price: float
    bb_upper_breaks: Dict[str, float]  # Timeframe -> bb_upper quebrado
    circuit_breaker_passed: bool
    liquidation_risk: bool


class CircuitBreakerResult(BaseModel):
    """Resultado da verificação do Circuit Breaker."""
    passed: bool
    current_price: float
    avg_max_variation: float
    simulated_adverse_price: float
    liquidation_price: float
    would_liquidate: bool
    reason: str = ""


class EntryTriggerEngine:
    """
    Engine de Gatilho de Entrada Avançado.
    
    Implementa:
    1. Normalização de tempo (timeframes para minutos)
    2. Condição de Cascata (Filtro Base)
    3. Multiplicadores de Entrada (Posição)
    4. Proteção Anti-Liquidação (Circuit Breaker)
    5. Gestão de Ordens Abertas (Reavaliação)
    """
    
    def __init__(
        self,
        base_entry_value: float = 100.0,
        leverage: float = 10.0,
        reevaluation_interval_minutes: int = 15,
    ):
        """
        Inicializa o EntryTriggerEngine.
        
        Args:
            base_entry_value: Valor base para entrada (antes do multiplicador).
            leverage: Alavancagem padrão para cálculos de liquidação.
            reevaluation_interval_minutes: Intervalo para reavaliar posições abertas.
        """
        self.base_entry_value = base_entry_value
        self.leverage = leverage
        self.reevaluation_interval_minutes = reevaluation_interval_minutes
        
        # Cache de estatísticas por símbolo/timeframe
        self._stats_cache: Dict[str, Dict[str, KlineStats]] = {}
        
        # Posições abertas
        self.open_positions: Dict[str, OpenPosition] = {}
        
        # Histórico de sinais bloqueados pelo circuit breaker
        self.blocked_signals: List[EntrySignal] = []
        
        # Histórico de sinais confirmados
        self.confirmed_signals: List[EntrySignal] = []
        
        logger.info(
            f"EntryTriggerEngine initialized with base_value={base_entry_value}, "
            f"leverage={leverage}, reeval_interval={reevaluation_interval_minutes}m"
        )
    
    @staticmethod
    def normalize_timeframe_to_minutes(timeframe: str) -> int:
        """
        Converte um timeframe para minutos.
        
        Args:
            timeframe: String do timeframe (ex: "5m", "1h", "1d").
            
        Returns:
            Número de minutos correspondente.
            
        Raises:
            ValueError: Se o timeframe não for reconhecido.
        """
        if timeframe in TIMEFRAME_TO_MINUTES:
            return TIMEFRAME_TO_MINUTES[timeframe]
        raise ValueError(f"Unknown timeframe: {timeframe}")
    
    @staticmethod
    def get_superior_timeframe(timeframe: str) -> Optional[str]:
        """
        Obtém o timeframe imediatamente superior na sequência.
        
        Args:
            timeframe: Timeframe atual.
            
        Returns:
            Timeframe superior ou None se for o último.
        """
        try:
            idx = TIMEFRAME_SEQUENCE.index(timeframe)
            if idx < len(TIMEFRAME_SEQUENCE) - 1:
                return TIMEFRAME_SEQUENCE[idx + 1]
            return None
        except ValueError:
            return None
    
    @staticmethod
    def get_inferior_timeframe(timeframe: str) -> Optional[str]:
        """
        Obtém o timeframe imediatamente inferior na sequência.
        
        Args:
            timeframe: Timeframe atual.
            
        Returns:
            Timeframe inferior ou None se for o primeiro.
        """
        try:
            idx = TIMEFRAME_SEQUENCE.index(timeframe)
            if idx > 0:
                return TIMEFRAME_SEQUENCE[idx - 1]
            return None
        except ValueError:
            return None
    
    def update_stats_cache(self, stats: KlineStats):
        """
        Atualiza o cache de estatísticas.
        
        Args:
            stats: Estatísticas do símbolo/timeframe.
        """
        if stats.symbol not in self._stats_cache:
            self._stats_cache[stats.symbol] = {}
        self._stats_cache[stats.symbol][stats.timeframe] = stats
        logger.debug(f"Updated stats cache for {stats.symbol} {stats.timeframe}")
    
    def get_avg_max_variation(self, symbol: str, timeframe: str = "1h") -> float:
        """
        Obtém a avg_max_variation (Média Maluca de Variação Máxima) para um símbolo.
        
        Args:
            symbol: Símbolo do ativo.
            timeframe: Timeframe para obter as estatísticas (padrão: 1h).
            
        Returns:
            Valor da avg_max_variation ou 0.0 se não encontrado.
        """
        if symbol in self._stats_cache and timeframe in self._stats_cache[symbol]:
            return self._stats_cache[symbol][timeframe].all_max_variation
        return 0.0
    
    def get_avg_min_variation(self, symbol: str, timeframe: str = "1h") -> float:
        """
        Obtém a avg_min_variation para um símbolo.
        
        Args:
            symbol: Símbolo do ativo.
            timeframe: Timeframe para obter as estatísticas.
            
        Returns:
            Valor da avg_min_variation ou 0.0 se não encontrado.
        """
        if symbol in self._stats_cache and timeframe in self._stats_cache[symbol]:
            return self._stats_cache[symbol][timeframe].all_min_variation
        return 0.0
    
    def check_cascade_condition(
        self,
        symbol: str,
        bb_data: Dict[str, BBData],
        target_timeframe: str
    ) -> Tuple[bool, Dict[str, float]]:
        """
        Verifica a condição de cascata para um símbolo.
        
        Para gerar sinal em um timeframe K, o preço atual deve ter rompido
        a bb_upper do timeframe imediatamente superior (K+1).
        
        O sinal só é válido se as condições estiverem OK em 5m, 15m e 45m simultaneamente.
        
        Args:
            symbol: Símbolo do ativo.
            bb_data: Dicionário de BBData por timeframe.
            target_timeframe: Timeframe alvo para verificação.
            
        Returns:
            Tuple com (condição_atendida, dicionário de bb_upper quebrados).
        """
        bb_upper_breaks = {}
        
        # Primeiro verifica se os timeframes base estão OK
        for tf in BASE_TIMEFRAMES_REQUIRED:
            if tf not in bb_data:
                logger.debug(f"Cascade failed: missing {tf} data for {symbol}")
                return False, bb_upper_breaks
            
            if bb_data[tf].current_price >= bb_data[tf].bb_upper:
                bb_upper_breaks[tf] = bb_data[tf].bb_upper
            else:
                logger.debug(
                    f"Cascade failed: {symbol} price {bb_data[tf].current_price} "
                    f"< bb_upper {bb_data[tf].bb_upper} at {tf}"
                )
                return False, bb_upper_breaks
        
        # Verifica a condição de cascata para o target_timeframe
        # O preço deve ter rompido a bb_upper do timeframe superior
        superior_tf = self.get_superior_timeframe(target_timeframe)
        
        if superior_tf and superior_tf in bb_data:
            if bb_data[target_timeframe].current_price >= bb_data[superior_tf].bb_upper:
                bb_upper_breaks[superior_tf] = bb_data[superior_tf].bb_upper
                logger.info(
                    f"Cascade condition met for {symbol}: price broke {superior_tf} BB upper",
                    action="CASCADE_MET"
                )
                return True, bb_upper_breaks
            else:
                logger.debug(
                    f"Cascade failed: {symbol} price {bb_data[target_timeframe].current_price} "
                    f"< {superior_tf} bb_upper {bb_data[superior_tf].bb_upper}"
                )
                return False, bb_upper_breaks
        
        # Se não há timeframe superior, verifica apenas os base
        logger.info(f"Cascade base condition met for {symbol} (no superior timeframe)")
        return True, bb_upper_breaks
    
    def calculate_position_multiplier(self, confirmed_timeframe: str) -> int:
        """
        Calcula o multiplicador de posição baseado no timeframe confirmado.
        
        Regras:
        - 1h (60m) → Multiplicador x1 (Base)
        - 4h (240m) → Multiplicador x2
        - 12h (720m) → Multiplicador x3
        - 1d (1440m) → Multiplicador x4
        
        Args:
            confirmed_timeframe: Timeframe confirmado para o sinal.
            
        Returns:
            Multiplicador de posição.
        """
        return ENTRY_MULTIPLIERS.get(confirmed_timeframe, 1)
    
    def calculate_entry_value(self, base_value: float, multiplier: int) -> float:
        """
        Calcula o valor de entrada usando a fórmula:
        Valor_Entrada = Valor_Base * Multiplicador
        
        Args:
            base_value: Valor base da entrada.
            multiplier: Multiplicador do timeframe.
            
        Returns:
            Valor calculado da entrada.
        """
        return base_value * multiplier
    
    def calculate_liquidation_price(
        self,
        entry_price: float,
        position_type: str = "LONG",
        leverage: float = 10.0
    ) -> float:
        """
        Calcula o preço de liquidação considerando alavancagem.
        
        Para LONG: Liquidation = Entry * (1 - 1/leverage)
        Para SHORT: Liquidation = Entry * (1 + 1/leverage)
        
        Args:
            entry_price: Preço de entrada.
            position_type: Tipo de posição (LONG ou SHORT).
            leverage: Alavancagem utilizada.
            
        Returns:
            Preço de liquidação estimado.
        """
        if position_type.upper() == "LONG":
            return entry_price * (1 - 1 / leverage)
        else:  # SHORT
            return entry_price * (1 + 1 / leverage)
    
    def check_circuit_breaker(
        self,
        symbol: str,
        current_price: float,
        position_type: str = "LONG",
        leverage: float = 10.0,
        stats_timeframe: str = "1h"
    ) -> CircuitBreakerResult:
        """
        Verifica o Circuit Breaker Anti-Liquidação.
        
        Antes de abrir qualquer ordem, simula um movimento adverso imediato
        usando a métrica avg_max_variation.
        
        Regra de Bloqueio: Se (Preço_Atual - avg_max_variation) atingir ou cruzar
        o Preço de Liquidação, a ordem deve ser CANCELADA/BLOQUEADA.
        
        Args:
            symbol: Símbolo do ativo.
            current_price: Preço atual do ativo.
            position_type: Tipo de posição (LONG ou SHORT).
            leverage: Alavancagem considerada.
            stats_timeframe: Timeframe para obter as estatísticas.
            
        Returns:
            CircuitBreakerResult com o resultado da verificação.
        """
        avg_max_variation = self.get_avg_max_variation(symbol, stats_timeframe)
        
        if avg_max_variation <= 0:
            logger.warning(f"No avg_max_variation data for {symbol}, allowing trade")
            return CircuitBreakerResult(
                passed=True,
                current_price=current_price,
                avg_max_variation=0.0,
                simulated_adverse_price=current_price,
                liquidation_price=0.0,
                would_liquidate=False,
                reason="No variation data available"
            )
        
        # Calcula preço de liquidação
        liquidation_price = self.calculate_liquidation_price(
            current_price, position_type, leverage
        )
        
        # Simula movimento adverso
        if position_type.upper() == "LONG":
            # Para LONG, movimento adverso é queda
            simulated_adverse_price = current_price - avg_max_variation
            would_liquidate = simulated_adverse_price <= liquidation_price
        else:
            # Para SHORT, movimento adverso é alta
            simulated_adverse_price = current_price + avg_max_variation
            would_liquidate = simulated_adverse_price >= liquidation_price
        
        passed = not would_liquidate
        
        result = CircuitBreakerResult(
            passed=passed,
            current_price=current_price,
            avg_max_variation=avg_max_variation,
            simulated_adverse_price=simulated_adverse_price,
            liquidation_price=liquidation_price,
            would_liquidate=would_liquidate,
            reason="" if passed else f"Simulated adverse move would trigger liquidation"
        )
        
        if not passed:
            logger.warning(
                f"CIRCUIT BREAKER TRIGGERED for {symbol}: "
                f"Current={current_price}, AvgMaxVar={avg_max_variation}, "
                f"SimulatedAdverse={simulated_adverse_price}, Liquidation={liquidation_price}",
                action="CIRCUIT_BREAKER_BLOCK"
            )
        else:
            logger.debug(
                f"Circuit breaker passed for {symbol}: "
                f"Current={current_price}, AvgMaxVar={avg_max_variation}, "
                f"Liquidation={liquidation_price}",
                action="CIRCUIT_BREAKER_PASS"
            )
        
        return result
    
    def evaluate_entry_signal(
        self,
        symbol: str,
        bb_data: Dict[str, BBData],
        base_value: Optional[float] = None,
        position_type: str = "LONG"
    ) -> Optional[EntrySignal]:
        """
        Avalia se deve gerar um sinal de entrada para um símbolo.
        
        Args:
            symbol: Símbolo do ativo.
            bb_data: Dados de Bollinger Bands por timeframe.
            base_value: Valor base para cálculo (usa o default se None).
            position_type: Tipo de posição (LONG ou SHORT).
            
        Returns:
            EntrySignal se conditions forem atendidas, None caso contrário.
        """
        if not bb_data:
            return None
        
        base_value = base_value or self.base_entry_value
        
        # Encontra o timeframe mais alto confirmado
        confirmed_timeframe = None
        for tf in reversed(TIMEFRAME_SEQUENCE):
            if tf in bb_data and tf in ENTRY_MULTIPLIERS:
                if bb_data[tf].current_price >= bb_data[tf].bb_upper:
                    confirmed_timeframe = tf
                    break
        
        if not confirmed_timeframe:
            logger.debug(f"No confirmed timeframe for {symbol}")
            return None
        
        # Verifica condição de cascata
        cascade_ok, bb_upper_breaks = self.check_cascade_condition(
            symbol, bb_data, confirmed_timeframe
        )
        
        if not cascade_ok:
            return None
        
        # Calcula multiplicador e valor de entrada
        multiplier = self.calculate_position_multiplier(confirmed_timeframe)
        entry_value = self.calculate_entry_value(base_value, multiplier)
        
        # Verifica Circuit Breaker
        current_price = bb_data[confirmed_timeframe].current_price
        cb_result = self.check_circuit_breaker(
            symbol, current_price, position_type, self.leverage
        )
        
        signal = EntrySignal(
            symbol=symbol,
            timestamp=datetime.now(timezone.utc),
            confirmed_timeframe=confirmed_timeframe,
            multiplier=multiplier,
            base_value=base_value,
            entry_value=entry_value,
            current_price=current_price,
            bb_upper_breaks=bb_upper_breaks,
            circuit_breaker_passed=cb_result.passed,
            liquidation_risk=cb_result.would_liquidate
        )
        
        if cb_result.passed:
            self.confirmed_signals.append(signal)
            logger.info(
                f"ENTRY SIGNAL CONFIRMED for {symbol}: "
                f"Timeframe={confirmed_timeframe}, Multiplier={multiplier}, "
                f"Value={entry_value}",
                action="ENTRY_SIGNAL"
            )
        else:
            self.blocked_signals.append(signal)
            logger.warning(
                f"ENTRY SIGNAL BLOCKED by Circuit Breaker for {symbol}",
                action="ENTRY_BLOCKED"
            )
        
        return signal
    
    def open_position(
        self,
        signal: EntrySignal,
        stop_loss_pct: float = 0.02,
        take_profit_pct: float = 0.05
    ) -> Optional[OpenPosition]:
        """
        Abre uma posição baseada em um sinal de entrada.
        
        Args:
            signal: Sinal de entrada confirmado.
            stop_loss_pct: Percentual de stop loss.
            take_profit_pct: Percentual de take profit.
            
        Returns:
            OpenPosition se criada, None se falhar.
        """
        if not signal.circuit_breaker_passed:
            logger.warning(f"Cannot open position: Circuit breaker not passed for {signal.symbol}")
            return None
        
        # Calcula preços de SL e TP
        stop_loss = signal.current_price * (1 - stop_loss_pct)
        take_profit = signal.current_price * (1 + take_profit_pct)
        
        # Calcula preço de liquidação
        liquidation_price = self.calculate_liquidation_price(
            signal.current_price, "LONG", self.leverage
        )
        
        position = OpenPosition(
            symbol=signal.symbol,
            entry_time=signal.timestamp,
            entry_price=signal.current_price,
            position_size=signal.entry_value,
            leverage=self.leverage,
            timeframe_confirmed=signal.confirmed_timeframe,
            multiplier=signal.multiplier,
            liquidation_price=liquidation_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            last_reevaluation=datetime.now(timezone.utc)
        )
        
        self.open_positions[signal.symbol] = position
        logger.info(
            f"POSITION OPENED for {signal.symbol}: "
            f"Size={position.position_size}, Entry={position.entry_price}, "
            f"SL={stop_loss}, TP={take_profit}",
            action="POSITION_OPENED"
        )
        
        return position
    
    def should_reevaluate_position(self, position: OpenPosition) -> bool:
        """
        Verifica se é hora de reavaliar uma posição aberta.
        
        Reavaliação ocorre a cada 15 minutos (configurável).
        
        Args:
            position: Posição aberta para verificar.
            
        Returns:
            True se deve reavaliar, False caso contrário.
        """
        now = datetime.now(timezone.utc)
        elapsed_minutes = (now - position.last_reevaluation).total_seconds() / 60
        return elapsed_minutes >= self.reevaluation_interval_minutes
    
    def reevaluate_position(
        self,
        symbol: str,
        current_price: float,
        bb_data: Dict[str, BBData],
        superior_timeframe_value: Optional[float] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Reavalia uma posição aberta.
        
        Se a condição de sinal persistir no reteste, recalcula o tamanho da posição:
        Novo_Valor = Valor_Timeframe_Superior * 2
        
        Args:
            symbol: Símbolo da posição.
            current_price: Preço atual.
            bb_data: Dados de BB atuais.
            superior_timeframe_value: Valor do timeframe superior (se aplicável).
            
        Returns:
            Dicionário com resultado da reavaliação ou None se sem posição.
        """
        if symbol not in self.open_positions:
            return None
        
        position = self.open_positions[symbol]
        
        if not self.should_reevaluate_position(position):
            return {"status": "waiting_reevaluation", "symbol": symbol}
        
        # Verifica se condição de sinal persiste
        cascade_ok, _ = self.check_cascade_condition(symbol, bb_data, position.timeframe_confirmed)
        
        if not cascade_ok:
            logger.info(
                f"Reevaluation: Signal condition no longer met for {symbol}",
                action="REEVAL_NO_SIGNAL"
            )
            position.last_reevaluation = datetime.now(timezone.utc)
            return {
                "status": "signal_lost",
                "symbol": symbol,
                "action": "monitor_exit"
            }
        
        # Recalcula tamanho da posição se houver valor do timeframe superior
        if superior_timeframe_value is not None:
            new_value = superior_timeframe_value * 2
            old_value = position.position_size
            position.position_size = new_value
            
            logger.info(
                f"POSITION RESIZED for {symbol}: "
                f"Old={old_value}, New={new_value}",
                action="POSITION_RESIZED"
            )
            
            position.last_reevaluation = datetime.now(timezone.utc)
            
            return {
                "status": "resized",
                "symbol": symbol,
                "old_value": old_value,
                "new_value": new_value
            }
        
        position.last_reevaluation = datetime.now(timezone.utc)
        
        return {
            "status": "signal_persists",
            "symbol": symbol,
            "current_value": position.position_size
        }
    
    def close_position(
        self,
        symbol: str,
        exit_price: float,
        reason: str = ""
    ) -> Optional[Dict[str, Any]]:
        """
        Fecha uma posição aberta.
        
        Args:
            symbol: Símbolo da posição.
            exit_price: Preço de saída.
            reason: Motivo do fechamento.
            
        Returns:
            Dicionário com detalhes do fechamento ou None se sem posição.
        """
        if symbol not in self.open_positions:
            return None
        
        position = self.open_positions[symbol]
        
        # Calcula P&L
        pnl_pct = (exit_price - position.entry_price) / position.entry_price * 100
        pnl_value = position.position_size * pnl_pct / 100
        
        result = {
            "symbol": symbol,
            "entry_price": position.entry_price,
            "exit_price": exit_price,
            "position_size": position.position_size,
            "pnl_pct": pnl_pct,
            "pnl_value": pnl_value,
            "reason": reason,
            "close_time": datetime.now(timezone.utc)
        }
        
        del self.open_positions[symbol]
        
        logger.info(
            f"POSITION CLOSED for {symbol}: "
            f"PnL={pnl_value:.2f} ({pnl_pct:.2f}%), Reason={reason}",
            action="POSITION_CLOSED"
        )
        
        return result
    
    def check_stop_loss_take_profit(
        self,
        symbol: str,
        current_price: float
    ) -> Optional[Dict[str, Any]]:
        """
        Verifica se uma posição atingiu stop loss ou take profit.
        
        Args:
            symbol: Símbolo da posição.
            current_price: Preço atual.
            
        Returns:
            Resultado do fechamento se acionado, None caso contrário.
        """
        if symbol not in self.open_positions:
            return None
        
        position = self.open_positions[symbol]
        
        # Verifica Stop Loss
        if position.stop_loss and current_price <= position.stop_loss:
            return self.close_position(symbol, current_price, "STOP_LOSS")
        
        # Verifica Take Profit
        if position.take_profit and current_price >= position.take_profit:
            return self.close_position(symbol, current_price, "TAKE_PROFIT")
        
        # Verifica Liquidação
        if current_price <= position.liquidation_price:
            return self.close_position(symbol, current_price, "LIQUIDATION")
        
        return None
    
    def get_engine_status(self) -> Dict[str, Any]:
        """
        Retorna o status atual do engine.
        
        Returns:
            Dicionário com status completo do engine.
        """
        return {
            "open_positions_count": len(self.open_positions),
            "open_positions": [
                {
                    "symbol": p.symbol,
                    "entry_price": p.entry_price,
                    "position_size": p.position_size,
                    "multiplier": p.multiplier,
                    "timeframe": p.timeframe_confirmed,
                    "liquidation_price": p.liquidation_price,
                    "stop_loss": p.stop_loss,
                    "take_profit": p.take_profit,
                }
                for p in self.open_positions.values()
            ],
            "confirmed_signals_count": len(self.confirmed_signals),
            "blocked_signals_count": len(self.blocked_signals),
            "base_entry_value": self.base_entry_value,
            "leverage": self.leverage,
        }
    
    def clear_cache(self):
        """Limpa o cache de estatísticas."""
        self._stats_cache.clear()
        logger.info("Stats cache cleared")
    
    def reset_signals_history(self):
        """Reseta o histórico de sinais."""
        self.confirmed_signals.clear()
        self.blocked_signals.clear()
        logger.info("Signals history reset")
