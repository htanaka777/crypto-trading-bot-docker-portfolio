"""FastAPI application for the Phemex trading bot portfolio."""

from __future__ import annotations

import logging
import secrets
import signal as sig_module
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal, Optional

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import config
from exchange import create_exchange
from models import ParsedSignal
from signal_parser import is_valid_signal, parse_signal
from trade_engine import TradeEngine


STATIC_DIR = Path(__file__).resolve().parent / "static"

STATE_LABELS = {
    0: "受信済み / received",
    5: "エントリー発注済み / entry placed",
    10: "ポジション保有 / open",
    12: "DCA発注済み / DCA triggered",
    15: "利益確定 / closed by TP",
    16: "損切り / closed by SL",
    17: "キャンセル / cancelled",
    22: "エラー / error",
}


class SignalRequest(BaseModel):
    signal_id: int = Field(description="Idempotency key")
    text: str = Field(
        description="Trading signal text",
        json_schema_extra={
            "example": (
                "coin: BTCUSDT\n"
                "side: buy\n"
                "ep: 95000 ~ 96000\n"
                "tp1: 98000\n"
                "tp2: 100000\n"
                "tp3: 103000\n"
                "sl: 93000"
            )
        },
    )


class SignalResponse(BaseModel):
    ok: bool
    trade_id: Optional[int]
    symbol: Optional[str]
    message: str


class TradeResponse(BaseModel):
    id: Optional[int]
    signal_id: int
    symbol: str
    side: str
    state: int
    state_label: str
    entry_price: Optional[str]
    entry_qty: Optional[str]
    tp1_price: Optional[str]
    tp2_price: Optional[str]
    tp3_price: Optional[str]
    sl_price: Optional[str]
    close_price: Optional[str]
    realized_pnl: Optional[str]
    created_at: Optional[str]
    updated_at: Optional[str]


class DemoScenarioRequest(BaseModel):
    outcome: Literal["tp", "sl"]


class SlidingWindowRateLimiter:
    """Small in-process limiter for write endpoints."""

    def __init__(self, requests: int, window_sec: int) -> None:
        self.requests = max(1, requests)
        self.window_sec = max(1, window_sec)
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        threshold = now - self.window_sec
        with self._lock:
            events = self._events[key]
            while events and events[0] <= threshold:
                events.popleft()
            if len(events) >= self.requests:
                return False
            events.append(now)
            return True


class SWApp:
    """FastAPI, trade engine, SQLite, and background monitoring."""

    def __init__(self) -> None:
        self.log = logging.getLogger("sw")
        self._setup_logging()
        self._stop = threading.Event()

        if not config.DEMO_MODE and not config.ADMIN_API_KEY:
            raise ValueError("ADMIN_API_KEY is required when DEMO_MODE=false")

        exchange = create_exchange(
            api_key=config.PHEMEX_API_KEY,
            api_secret=config.PHEMEX_API_SECRET,
            testnet=config.PHEMEX_TESTNET,
            demo_mode=config.DEMO_MODE,
            log=self.log,
        )
        self.exchange = exchange
        self.engine = TradeEngine(exchange=exchange, db_path=config.DB_PATH)
        self.engine.initialize_schema()
        self._write_limiter = SlidingWindowRateLimiter(
            requests=config.WRITE_RATE_LIMIT_REQUESTS,
            window_sec=config.WRITE_RATE_LIMIT_WINDOW_SEC,
        )

        self.app = FastAPI(
            title="Phemex Trading Bot Portfolio",
            description=(
                "Docker Composeで動作する暗号資産自動売買ポートフォリオです。"
                "デモモードでは外部取引所へ注文を送信しません。"
            ),
            version="1.1.0",
        )
        if config.ALLOWED_ORIGINS:
            self.app.add_middleware(
                CORSMiddleware,
                allow_origins=config.ALLOWED_ORIGINS,
                allow_credentials=False,
                allow_methods=["GET", "POST"],
                allow_headers=["Content-Type", "X-Admin-Key"],
            )
        self._mount_security_headers()
        self.app.mount(
            "/assets",
            StaticFiles(directory=STATIC_DIR),
            name="assets",
        )
        self._mount_routes()

    def _setup_logging(self) -> None:
        logging.basicConfig(
            level=getattr(logging, config.LOG_LEVEL, logging.INFO),
            format=config.LOG_FORMAT,
        )

    def _mount_security_headers(self) -> None:
        @self.app.middleware("http")
        async def add_security_headers(request: Request, call_next):
            response = await call_next(request)
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Permissions-Policy"] = (
                "camera=(), microphone=(), geolocation=()"
            )
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "img-src 'self' data: https://fastapi.tiangolo.com; "
                "connect-src 'self'"
            )
            return response

    def _mount_routes(self) -> None:
        app = self.app

        def mode_name() -> str:
            if config.DEMO_MODE:
                return "demo"
            return "testnet" if config.PHEMEX_TESTNET else "live"

        def enforce_rate_limit(request: Request) -> None:
            client = request.client.host if request.client else "unknown"
            if not self._write_limiter.allow(client):
                raise HTTPException(
                    status_code=429,
                    detail="Write request rate limit exceeded",
                    headers={
                        "Retry-After": str(config.WRITE_RATE_LIMIT_WINDOW_SEC)
                    },
                )

        def require_write_access(
            request: Request,
            x_admin_key: Optional[str] = Header(default=None),
        ) -> None:
            enforce_rate_limit(request)
            if config.DEMO_MODE:
                return
            if not x_admin_key or not secrets.compare_digest(
                x_admin_key, config.ADMIN_API_KEY
            ):
                raise HTTPException(
                    status_code=401,
                    detail="A valid X-Admin-Key header is required",
                )

        @app.get("/", include_in_schema=False)
        def dashboard():
            return FileResponse(STATIC_DIR / "index.html")

        @app.get("/api/info", tags=["System"], summary="API information")
        def api_info():
            return {
                "name": "Phemex Trading Bot Portfolio",
                "exchange": "phemex",
                "mode": mode_name(),
                "docs": "/docs",
                "health": "/health",
            }

        @app.get("/health", tags=["System"], summary="Health check")
        def health():
            return {
                "status": "ok",
                "exchange": "phemex",
                "mode": mode_name(),
                "testnet": config.PHEMEX_TESTNET,
                "running": self.engine.is_running(),
                "monitor_interval_sec": config.MONITOR_INTERVAL_SEC,
            }

        @app.get(
            "/api/dashboard",
            tags=["Portfolio"],
            summary="Public dashboard data",
        )
        def dashboard_data():
            trades = self.engine.fetch_all_trades()
            return {
                "mode": mode_name(),
                "external_orders_enabled": not config.DEMO_MODE,
                "running": self.engine.is_running(),
                "stats": {
                    "total": len(trades),
                    "open": sum(t.state < 15 for t in trades),
                    "tp": sum(t.state == 15 for t in trades),
                    "sl": sum(t.state == 16 for t in trades),
                    "errors": sum(t.state == 22 for t in trades),
                },
                "trades": [_to_trade_response(t) for t in trades[:20]],
            }

        @app.post(
            "/demo/scenario",
            tags=["Portfolio"],
            summary="Run a safe simulated trade",
        )
        def run_demo_scenario(
            req: DemoScenarioRequest,
            request: Request,
        ):
            enforce_rate_limit(request)
            if not config.DEMO_MODE:
                raise HTTPException(
                    status_code=404,
                    detail="Public demo scenarios are disabled",
                )

            parsed = parse_signal(
                "coin: BTCUSDT\n"
                "side: buy\n"
                "ep: 95000 ~ 96000\n"
                "tp1: 98000\n"
                "tp2: 100000\n"
                "tp3: 103000\n"
                "sl: 93000"
            )
            trade_id = self.engine.process_signal(parsed, time.time_ns())
            if trade_id is None:
                raise HTTPException(
                    status_code=409,
                    detail="Trading is currently stopped",
                )
            trade = self.engine.complete_demo_trade(trade_id, req.outcome)
            if trade is None:
                raise HTTPException(status_code=500, detail="Trade was not created")

            is_tp = req.outcome == "tp"
            return {
                "outcome": req.outcome,
                "trade": _to_trade_response(trade),
                "timeline": [
                    {"state": 0, "label": "シグナル受信"},
                    {"state": 5, "label": "エントリー発注"},
                    {"state": 10, "label": "TP / SL設定"},
                    {
                        "state": 15 if is_tp else 16,
                        "label": "利益確定" if is_tp else "損切り",
                    },
                ],
                "prices": (
                    [95000, 95350, 95800, 96000, 96800, 97400, 98000]
                    if is_tp
                    else [95000, 95800, 96000, 95400, 94600, 93800, 93000]
                ),
            }

        @app.post(
            "/signal",
            response_model=SignalResponse,
            tags=["Trading"],
            summary="Receive trade signal",
        )
        def receive_signal(
            req: SignalRequest,
            _: None = Depends(require_write_access),
        ) -> SignalResponse:
            parsed: ParsedSignal = parse_signal(req.text)
            if not is_valid_signal(parsed):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Invalid signal format. "
                        f"coin={parsed.coin}, side={parsed.side}, "
                        f"ep_high={parsed.ep_high}, tp1={parsed.tp1}, "
                        f"sl={parsed.sl}"
                    ),
                )

            if parsed.is_close_all:
                return SignalResponse(
                    ok=True,
                    trade_id=None,
                    symbol=parsed.coin,
                    message=f"Close-all signal for {parsed.coin} acknowledged",
                )

            try:
                trade_id = self.engine.process_signal(parsed, req.signal_id)
            except Exception as exc:
                self.log.exception("[app] process_signal error")
                raise HTTPException(
                    status_code=500,
                    detail=f"Internal error: {exc}",
                ) from exc

            return SignalResponse(
                ok=True,
                trade_id=trade_id,
                symbol=parsed.coin,
                message=(
                    f"Signal accepted. trade_id={trade_id}"
                    if trade_id
                    else "Signal skipped (already processed or system stopped)"
                ),
            )

        @app.post(
            "/admin/exchange/check",
            tags=["System"],
            summary="Check Phemex authentication",
        )
        def check_exchange_connection(
            _: None = Depends(require_write_access),
        ):
            if config.DEMO_MODE:
                raise HTTPException(
                    status_code=409,
                    detail="Phemex接続確認はTestnetモードで使用してください",
                )
            try:
                status = self.exchange.check_connection()
            except Exception as exc:
                self.log.warning(
                    "[exchange] connection check failed: %s",
                    exc,
                )
                raise HTTPException(
                    status_code=502,
                    detail=(
                        "Phemex Testnetの認証に失敗しました。"
                        "Testnetで発行したAPIキーとシークレットを確認してください"
                    ),
                ) from exc
            return {
                "ok": True,
                "exchange": "phemex",
                "mode": mode_name(),
                "balance_usdt": str(status["balance_usdt"]),
                "message": "Phemex Testnetへの認証に成功しました",
            }

        @app.get(
            "/trades",
            response_model=list[TradeResponse],
            tags=["Trading"],
            summary="List trades",
        )
        def list_trades(open_only: bool = False) -> list[TradeResponse]:
            trades = (
                self.engine.fetch_open_trades()
                if open_only
                else self.engine.fetch_all_trades()
            )
            return [_to_trade_response(t) for t in trades]

        @app.get(
            "/trades/{trade_id}",
            response_model=TradeResponse,
            tags=["Trading"],
            summary="Trade detail",
        )
        def get_trade(trade_id: int) -> TradeResponse:
            trade = self.engine.fetch_trade(trade_id)
            if trade is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Trade {trade_id} not found",
                )
            return _to_trade_response(trade)

        @app.post("/stop", tags=["System"], summary="Stop trading")
        def stop_trading(_: None = Depends(require_write_access)):
            self.engine.execute_write(
                "UPDATE settings SET value='0', "
                "updated_at=strftime('%Y-%m-%dT%H:%M:%S','now','localtime') "
                "WHERE key='run'",
                purpose="stop_trading",
            )
            return {"ok": True, "message": "Trading stopped"}

        @app.post("/start", tags=["System"], summary="Resume trading")
        def start_trading(_: None = Depends(require_write_access)):
            self.engine.execute_write(
                "UPDATE settings SET value='1', "
                "updated_at=strftime('%Y-%m-%dT%H:%M:%S','now','localtime') "
                "WHERE key='run'",
                purpose="start_trading",
            )
            return {"ok": True, "message": "Trading started"}

    def _trade_monitor_loop(self) -> None:
        self.log.info("[monitor] thread started")
        while not self._stop.is_set():
            try:
                self.engine.run_monitor_cycle()
            except Exception:
                self.log.exception("[monitor] cycle error")
            self._stop.wait(timeout=config.MONITOR_INTERVAL_SEC)

    def _db_keepalive_loop(self) -> None:
        self.log.info("[keepalive] thread started")
        while not self._stop.is_set():
            try:
                with self.engine.cursor() as cur:
                    cur.execute("PRAGMA integrity_check")
            except Exception:
                self.log.exception("[keepalive] db ping error")
            self._stop.wait(timeout=config.DB_KEEPALIVE_INTERVAL_SEC)

    def _handle_shutdown(self, signum: int, frame) -> None:
        self.log.info("[shutdown] signal %s received", signum)
        self._stop.set()
        sys.exit(0)

    def start(self) -> None:
        sig_module.signal(sig_module.SIGINT, self._handle_shutdown)
        sig_module.signal(sig_module.SIGTERM, self._handle_shutdown)

        for name, target in (
            ("trade-monitor", self._trade_monitor_loop),
            ("db-keepalive", self._db_keepalive_loop),
        ):
            thread = threading.Thread(target=target, name=name, daemon=True)
            thread.start()

        self.log.info(
            "[startup] dashboard: http://%s:%s/",
            config.API_HOST,
            config.API_PORT,
        )
        uvicorn.run(
            self.app,
            host=config.API_HOST,
            port=config.API_PORT,
            log_level=config.LOG_LEVEL.lower(),
        )


def _decimal_text(value) -> Optional[str]:
    return str(value) if value is not None else None


def _to_trade_response(trade) -> TradeResponse:
    return TradeResponse(
        id=trade.id,
        signal_id=trade.signal_id,
        symbol=trade.symbol,
        side=trade.side,
        state=trade.state,
        state_label=STATE_LABELS.get(trade.state, f"unknown ({trade.state})"),
        entry_price=_decimal_text(trade.entry_price),
        entry_qty=_decimal_text(trade.entry_qty),
        tp1_price=_decimal_text(trade.tp1_price),
        tp2_price=_decimal_text(trade.tp2_price),
        tp3_price=_decimal_text(trade.tp3_price),
        sl_price=_decimal_text(trade.sl_price),
        close_price=_decimal_text(trade.close_price),
        realized_pnl=_decimal_text(trade.realized_pnl),
        created_at=trade.created_at,
        updated_at=trade.updated_at,
    )


if __name__ == "__main__":
    SWApp().start()
