const elements = {
  modeBadge: document.querySelector("#mode-badge"),
  orderBadge: document.querySelector("#order-badge"),
  demoControls: document.querySelector("#demo-controls"),
  testnetControls: document.querySelector("#testnet-controls"),
  demoWorkspace: document.querySelector("#demo-workspace"),
  runTp: document.querySelector("#run-tp"),
  runSl: document.querySelector("#run-sl"),
  adminKey: document.querySelector("#admin-key"),
  checkConnection: document.querySelector("#check-connection"),
  connectionStatus: document.querySelector("#connection-status"),
  refresh: document.querySelector("#refresh"),
  result: document.querySelector("#scenario-result"),
  timeline: document.querySelector("#timeline"),
  eventLog: document.querySelector("#event-log"),
  tradeRows: document.querySelector("#trade-rows"),
  status: document.querySelector("#system-status"),
  canvas: document.querySelector("#price-chart"),
};

const defaultPrices = [95000, 95150, 94950, 95300, 95600, 95400, 95800];
let currentMode = "demo";
let requestBusy = false;

function money(value, digits = 2) {
  if (value === null || value === undefined || value === "") return "-";
  const number = Number(value);
  return Number.isFinite(number)
    ? number.toLocaleString("ja-JP", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      })
    : "-";
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function stateClass(state) {
  if (state === 15) return "state-pill state-tp";
  if (state === 16) return "state-pill state-sl";
  return "state-pill";
}

function pnlClass(value) {
  const number = Number(value);
  if (number > 0) return "pnl-positive";
  if (number < 0) return "pnl-negative";
  return "";
}

function setBusy(busy) {
  requestBusy = busy;
  elements.runTp.disabled = busy || currentMode !== "demo";
  elements.runSl.disabled = busy || currentMode !== "demo";
  elements.checkConnection.disabled = busy || currentMode === "demo";
  elements.refresh.disabled = busy;
}

function renderDashboard(data) {
  document.querySelector("#stat-total").textContent = data.stats.total;
  document.querySelector("#stat-open").textContent = data.stats.open;
  document.querySelector("#stat-tp").textContent = data.stats.tp;
  document.querySelector("#stat-sl").textContent = data.stats.sl;

  const demo = data.mode === "demo";
  currentMode = data.mode;
  elements.modeBadge.textContent = data.mode.toUpperCase();
  elements.modeBadge.className = demo ? "badge badge-demo" : "badge badge-live";
  elements.orderBadge.textContent = data.external_orders_enabled
    ? "外部注文有効"
    : "外部注文なし";
  elements.orderBadge.className = data.external_orders_enabled
    ? "badge badge-live"
    : "badge badge-safe";
  elements.status.textContent = data.running ? "稼働中" : "停止中";
  elements.status.style.color = data.running ? "var(--green)" : "var(--red)";
  elements.demoControls.hidden = !demo;
  elements.testnetControls.hidden = demo;
  elements.demoWorkspace.hidden = !demo;
  setBusy(requestBusy);

  if (!data.trades.length) {
    elements.tradeRows.innerHTML =
      '<tr><td colspan="8" class="empty-cell">まだ取引履歴はありません。</td></tr>';
    return;
  }

  elements.tradeRows.innerHTML = data.trades
    .map(
      (trade) => `
        <tr>
          <td>#${escapeHtml(trade.id)}</td>
          <td><strong>${escapeHtml(trade.symbol)}</strong></td>
          <td>${escapeHtml(trade.side.toUpperCase())}</td>
          <td><span class="${stateClass(trade.state)}">${escapeHtml(trade.state_label.split(" / ")[0])}</span></td>
          <td>${money(trade.entry_price)}</td>
          <td>${money(trade.close_price)}</td>
          <td class="${pnlClass(trade.realized_pnl)}">${trade.realized_pnl == null ? "-" : money(trade.realized_pnl, 4) + " USDT"}</td>
          <td>${escapeHtml(trade.updated_at || "-")}</td>
        </tr>
      `
    )
    .join("");
}

async function loadDashboard() {
  const response = await fetch("/api/dashboard", {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new Error(`Dashboard HTTP ${response.status}`);
  renderDashboard(await response.json());
}

function renderTimeline(timeline) {
  const items = elements.timeline.querySelectorAll("li");
  items.forEach((item, index) => {
    item.classList.toggle("active", index < timeline.length);
    if (timeline[index]) {
      item.querySelector("b").textContent = timeline[index].label;
    }
  });
}

function renderEvents(timeline, trade) {
  const now = new Date();
  elements.eventLog.innerHTML = timeline
    .map((event, index) => {
      const time = new Date(now.getTime() - (timeline.length - index - 1) * 650);
      const detail =
        index === 0
          ? `${trade.symbol} ${trade.side.toUpperCase()}`
          : index === 1
            ? `価格 ${money(trade.entry_price)} / 数量 ${escapeHtml(trade.entry_qty)}`
            : index === 2
              ? `TP ${money(trade.tp1_price)} / SL ${money(trade.sl_price)}`
              : `決済 ${money(trade.close_price)} / 損益 ${money(trade.realized_pnl, 4)} USDT`;
      return `
        <div class="event">
          <time>${time.toLocaleTimeString("ja-JP", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</time>
          <div>
            <strong>${escapeHtml(event.label)}</strong>
            <p>${detail}</p>
          </div>
        </div>
      `;
    })
    .join("");
}

function drawChart(prices, outcome = "neutral") {
  const canvas = elements.canvas;
  const rect = canvas.getBoundingClientRect();
  const ratio = Math.max(window.devicePixelRatio || 1, 1);
  canvas.width = Math.max(320, Math.floor(rect.width * ratio));
  canvas.height = Math.max(220, Math.floor(rect.height * ratio));

  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const width = canvas.width / ratio;
  const height = canvas.height / ratio;
  const pad = { top: 24, right: 62, bottom: 34, left: 14 };
  const plotWidth = width - pad.left - pad.right;
  const plotHeight = height - pad.top - pad.bottom;
  const min = Math.min(...prices) - 500;
  const max = Math.max(...prices) + 500;
  const x = (index) => pad.left + (plotWidth * index) / (prices.length - 1);
  const y = (value) => pad.top + ((max - value) / (max - min)) * plotHeight;

  ctx.clearRect(0, 0, width, height);
  ctx.font = '11px "Segoe UI", sans-serif';
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";

  for (let i = 0; i <= 4; i += 1) {
    const value = min + ((max - min) * i) / 4;
    const lineY = y(value);
    ctx.strokeStyle = "#e2e6ea";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad.left, lineY);
    ctx.lineTo(width - pad.right, lineY);
    ctx.stroke();
    ctx.fillStyle = "#6c7782";
    ctx.fillText(Math.round(value).toLocaleString("ja-JP"), width - 6, lineY);
  }

  const color =
    outcome === "tp" ? "#087f5b" : outcome === "sl" ? "#c92a2a" : "#185adb";
  const fill =
    outcome === "tp"
      ? "rgba(8, 127, 91, 0.10)"
      : outcome === "sl"
        ? "rgba(201, 42, 42, 0.10)"
        : "rgba(24, 90, 219, 0.08)";

  ctx.beginPath();
  prices.forEach((price, index) => {
    if (index === 0) ctx.moveTo(x(index), y(price));
    else ctx.lineTo(x(index), y(price));
  });
  ctx.lineTo(x(prices.length - 1), height - pad.bottom);
  ctx.lineTo(x(0), height - pad.bottom);
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();

  ctx.beginPath();
  prices.forEach((price, index) => {
    if (index === 0) ctx.moveTo(x(index), y(price));
    else ctx.lineTo(x(index), y(price));
  });
  ctx.strokeStyle = color;
  ctx.lineWidth = 2.5;
  ctx.lineJoin = "round";
  ctx.stroke();

  prices.forEach((price, index) => {
    ctx.beginPath();
    ctx.arc(x(index), y(price), index === prices.length - 1 ? 4 : 2.5, 0, Math.PI * 2);
    ctx.fillStyle = index === prices.length - 1 ? color : "#fff";
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.stroke();
  });
}

async function runScenario(outcome) {
  if (currentMode !== "demo") return;
  setBusy(true);
  elements.result.className = "result-label";
  elements.result.textContent = "シナリオを実行しています...";
  try {
    const response = await fetch("/demo/scenario", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ outcome }),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || `HTTP ${response.status}`);
    }
    const positive = data.outcome === "tp";
    elements.result.className = `result-label ${positive ? "positive" : "negative"}`;
    elements.result.textContent = `${positive ? "利益確定" : "損切り"} · ${money(data.trade.realized_pnl, 4)} USDT`;
    drawChart(data.prices, data.outcome);
    renderTimeline(data.timeline);
    renderEvents(data.timeline, data.trade);
    await loadDashboard();
  } catch (error) {
    elements.result.className = "result-label negative";
    elements.result.textContent = `実行できません: ${error.message}`;
  } finally {
    setBusy(false);
  }
}

async function checkConnection() {
  const adminKey = elements.adminKey.value.trim();
  if (!adminKey) {
    elements.connectionStatus.className = "connection-status error";
    elements.connectionStatus.textContent = "ADMIN_API_KEYを入力してください";
    return;
  }

  setBusy(true);
  elements.connectionStatus.className = "connection-status";
  elements.connectionStatus.textContent = "Phemex Testnetへ接続しています...";
  try {
    const response = await fetch("/admin/exchange/check", {
      method: "POST",
      headers: { "X-Admin-Key": adminKey },
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || `HTTP ${response.status}`);
    }
    elements.connectionStatus.className = "connection-status success";
    elements.connectionStatus.textContent =
      `接続成功 · 利用可能残高 ${money(data.balance_usdt, 4)} USDT`;
  } catch (error) {
    elements.connectionStatus.className = "connection-status error";
    elements.connectionStatus.textContent = `接続失敗 · ${error.message}`;
  } finally {
    setBusy(false);
  }
}

elements.runTp.addEventListener("click", () => runScenario("tp"));
elements.runSl.addEventListener("click", () => runScenario("sl"));
elements.checkConnection.addEventListener("click", checkConnection);
elements.refresh.addEventListener("click", async () => {
  setBusy(true);
  try {
    await loadDashboard();
  } finally {
    setBusy(false);
  }
});

window.addEventListener("resize", () => drawChart(defaultPrices));

drawChart(defaultPrices);
loadDashboard().catch((error) => {
  elements.tradeRows.innerHTML = `<tr><td colspan="8" class="empty-cell">読み込みに失敗しました: ${escapeHtml(error.message)}</td></tr>`;
});
