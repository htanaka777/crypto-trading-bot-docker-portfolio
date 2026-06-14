"""Application configuration loaded from environment variables."""

import os


def _get_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _get_float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


# Safe portfolio mode. No exchange API is called while this is true.
DEMO_MODE: bool = _get_bool("DEMO_MODE", True)

# Required for write operations when DEMO_MODE=false.
ADMIN_API_KEY: str = os.getenv("ADMIN_API_KEY", "")

# Phemex credentials are required only when DEMO_MODE=false.
PHEMEX_API_KEY: str = os.getenv("PHEMEX_API_KEY", "")
PHEMEX_API_SECRET: str = os.getenv("PHEMEX_API_SECRET", "")
PHEMEX_TESTNET: bool = _get_bool("PHEMEX_TESTNET", True)

# Trading parameters.
LEVERAGE: int = _get_int("LEVERAGE", 5)
ORDER_QUANTITY_USDT: float = _get_float("ORDER_QUANTITY_USDT", 200.0)
TP_RATIOS: list[float] = [0.8, 0.1, 0.1]
SL_RATIO: float = 1.0
USE_LIMIT_ENTRY: bool = _get_bool("USE_LIMIT_ENTRY", True)

# DCA settings.
DCA_ENABLED: bool = _get_bool("DCA_ENABLED", True)
DCA_DROP_PCT: float = _get_float("DCA_DROP_PCT", 0.02)
DCA_QUANTITY_USDT: float = _get_float("DCA_QUANTITY_USDT", 10.0)

# SQLite settings.
DB_PATH: str = os.getenv("DB_PATH", "data/sw_trading.db")
DB_WAL_MODE: bool = _get_bool("DB_WAL_MODE", True)

# HTTP server and background worker settings.
API_HOST: str = os.getenv("API_HOST", "127.0.0.1")
API_PORT: int = _get_int("API_PORT", 8000)
MONITOR_INTERVAL_SEC: int = _get_int("MONITOR_INTERVAL_SEC", 5 if DEMO_MODE else 30)
DB_KEEPALIVE_INTERVAL_SEC: int = _get_int("DB_KEEPALIVE_INTERVAL_SEC", 1800)

# Public HTTP security.
ALLOWED_ORIGINS: list[str] = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
WRITE_RATE_LIMIT_REQUESTS: int = _get_int("WRITE_RATE_LIMIT_REQUESTS", 10)
WRITE_RATE_LIMIT_WINDOW_SEC: int = _get_int("WRITE_RATE_LIMIT_WINDOW_SEC", 60)
MAX_DEMO_HISTORY: int = _get_int("MAX_DEMO_HISTORY", 100)

# Demo exchange settings.
DEMO_TICKER_PRICE: float = _get_float("DEMO_TICKER_PRICE", 95000.0)
DEMO_BALANCE_USDT: float = _get_float("DEMO_BALANCE_USDT", 10000.0)

# API rate limiting.
BUCKET_CAPACITY: float = _get_float("BUCKET_CAPACITY", 10.0)
BUCKET_FILL_RATE: float = _get_float("BUCKET_FILL_RATE", 4.0)

# Logging.
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FORMAT: str = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
