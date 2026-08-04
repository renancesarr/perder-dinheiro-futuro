"""
Logger configuration using structlog.
Outputs JSON logs with mandatory fields: timestamp (UTC), symbol, timeframe, action, status, duration_ms.

Log Levels (Custom):
- CRITICAL: System failures, crashes, unrecoverable errors.
- ERROR: Operation failed but system can continue (e.g., single symbol failure).
- WARNING: Potential issues, retries, rate limit approaching.
- SUCCESS: Operations completed successfully.
"""

import structlog
from datetime import timezone
from typing import Any, Optional
import logging
import sys

# Custom log level for SUCCESS (between INFO and WARNING)
SUCCESS_LEVEL_NUM = 25
logging.addLevelName(SUCCESS_LEVEL_NUM, "SUCCESS")

def success(self, message, *args, **kwargs):
    if self.isEnabledFor(SUCCESS_LEVEL_NUM):
        self._log(SUCCESS_LEVEL_NUM, message, args, **kwargs)

logging.Logger.success = success  # type: ignore

def add_timestamp(_, __, event_dict: dict[str, Any]) -> dict[str, Any]:
    """Add UTC timestamp to every log entry."""
    from datetime import datetime
    event_dict["timestamp"] = datetime.now(timezone.utc).isoformat()
    return event_dict

def add_default_fields(_, __, event_dict: dict[str, Any]) -> dict[str, Any]:
    """Ensure mandatory fields exist with defaults."""
    event_dict.setdefault("symbol", "N/A")
    event_dict.setdefault("timeframe", "N/A")
    event_dict.setdefault("action", "N/A")
    event_dict.setdefault("status", "N/A")
    event_dict.setdefault("duration_ms", None)
    return event_dict

def setup_logger() -> None:
    """Configure structlog with JSON output and custom levels."""
    
    # Configure standard logging handler
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    
    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(logging.DEBUG)
    
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            add_timestamp,
            add_default_fields,
            structlog.processors.TimeStamper(fmt="iso", override_existing=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer()
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

def get_logger() -> structlog.stdlib.BoundLogger:
    """Get a configured logger instance."""
    return structlog.get_logger()

# Convenience functions for direct usage
def log_critical(message: str, **kwargs) -> None:
    logger = get_logger()
    logger.critical(message, status="CRITICAL", **kwargs)

def log_error(message: str, **kwargs) -> None:
    logger = get_logger()
    logger.error(message, status="ERROR", **kwargs)

def log_warning(message: str, **kwargs) -> None:
    logger = get_logger()
    logger.warning(message, status="WARNING", **kwargs)

def log_success(message: str, **kwargs) -> None:
    logger = get_logger()
    logger.success(message, status="SUCCESS", **kwargs)
