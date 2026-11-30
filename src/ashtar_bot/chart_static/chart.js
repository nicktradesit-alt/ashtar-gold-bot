/* Read-only ASHTAR chart: polls /api/state and draws TradeLocker candles. */
(function () {
  const chartEl = document.getElementById("chart");
  const chart = LightweightCharts.createChart(chartEl, {
    layout: {
      background: { color: "#0b120d" },
      textColor: "#d4e8d6",
    },
    grid: {
      vertLines: { color: "#1a2a1d" },
      horzLines: { color: "#1a2a1d" },
    },
    rightPriceScale: { borderColor: "#1c2a1f" },
    timeScale: { timeVisible: true, secondsVisible: false, borderColor: "#1c2a1f" },
    crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
  });
  const candles = chart.addCandlestickSeries({
    upColor: "#2ecc71",
    downColor: "#e74c3c",
    borderVisible: false,
    wickUpColor: "#2ecc71",
    wickDownColor: "#e74c3c",
  });
  const nweMid = chart.addLineSeries({ color: "#8fbc8f", lineWidth: 1, priceLineVisible: false, lastValueVisible: false });
  const nweUpper = chart.addLineSeries({ color: "#2aa8a8", lineWidth: 2, priceLineVisible: false, lastValueVisible: true, title: "NWE upper" });
  const nweLower = chart.addLineSeries({ color: "#e74c3c", lineWidth: 2, priceLineVisible: false, lastValueVisible: true, title: "NWE lower" });
  const ema25 = chart.addLineSeries({ color: "#f1c40f", lineWidth: 1, priceLineVisible: false, lastValueVisible: true, title: "EMA 25 (1h)" });
  const ema50 = chart.addLineSeries({ color: "#e67e22", lineWidth: 1, priceLineVisible: false, lastValueVisible: true, title: "EMA 50 (1h)" });

  function fitOnce(data) {
    if (!fitOnce.done && data && data.length) {
      chart.timeScale().fitContent();
      fitOnce.done = true;
    }
  }

  function setText(id, value) {
    const el = document.getElementById(id);
    if (el) el.textContent = value;
  }

  function fmtPrice(value) {
    if (typeof value !== "number" || !isFinite(value)) return "—";
    return value.toFixed(2);
  }

  function applyHealth(health) {
    const badge = document.getElementById("health");
    const banner = document.getElementById("banner");
    const reason = (health && health.reason) || "unknown";
    const ok = !!(health && health.ok);
    badge.textContent = ok ? "feed ok" : reason;
    badge.className = "badge " + (ok ? "ok" : reason === "session_closed" ? "warn" : "bad");
    if (ok) {
      banner.className = "";
      banner.textContent = "";
      return;
    }
    const messages = {
      auth_lost: "Sign-in was lost. The chart has stopped updating. Restart ashtar chart to sign in again. No orders were sent.",
      stale_quote: "The quote feed is stale. Entries would be blocked. Showing the last received data.",
      stale_bars: "Closed bars are stale. Entries would be blocked. Showing the last received data.",
      session_closed: "The metals session looks closed (weekend heuristic). Last closed bars are shown; this is not broker session metadata.",
    };
    banner.textContent = messages[reason] || ("Feed not healthy: " + reason + ". Showing last received data only.");
    banner.className = "show";
  }

  function applyBias(bias) {
    const badge = document.getElementById("bias");
    const label = (bias && bias.label) || "unknown";
    const e4 = (bias && bias.ema_e4) || "unknown";
    badge.textContent = "bias " + label + " · EMA25/50 " + e4;
    badge.className = "badge " + (label === "long" ? "ok" : label === "short" ? "bad" : "warn");
  }

  async function refresh() {
    const response = await fetch("/api/state", { cache: "no-store" });
    if (!response.ok) throw new Error("state " + response.status);
    const state = await response.json();
    const data = Array.isArray(state.candles) ? state.candles : [];
    candles.setData(data);
    const ov = state.overlays || {};
    nweMid.setData(ov.nwe_mid || []);
    nweUpper.setData(ov.nwe_upper || []);
    nweLower.setData(ov.nwe_lower || []);
    ema25.setData(ov.ema25_1h || []);
    ema50.setData(ov.ema50_1h || []);
    fitOnce(data);
    applyHealth(state.health);
    applyBias(ov.bias);
    setText("tf", state.timeframe || "—");
    const q = state.quote || {};
    setText("bid", fmtPrice(q.bid));
    setText("ask", fmtPrice(q.ask));
    setText("quotetime", q.received_at ? q.received_at.replace("T", " ").replace("+00:00", " UTC") : "—");
    const last = state.last_closed_bar;
    if (last) {
      setText("lastbar", (last.open_time || "") + "  c " + fmtPrice(last.c));
    }
    const inst = state.instrument || {};
    if (inst.name) {
      document.title = "ASHTAR — " + inst.name + " (read-only)";
    }
  }

  window.addEventListener("resize", function () { chart.resize(chartEl.clientWidth, chartEl.clientHeight); });
  refresh().catch(function (err) {
    applyHealth({ ok: false, reason: "chart_fetch_failed" });
    document.getElementById("banner").textContent = "Could not load /api/state: " + err;
    document.getElementById("banner").className = "show";
  });
  setInterval(function () {
    refresh().catch(function () { /* keep last frame; next tick retries */ });
  }, 1000);
})();
