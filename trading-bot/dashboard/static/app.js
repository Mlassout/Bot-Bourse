/* ============================================================
   Route Bot — Dashboard WebSocket client
   ============================================================ */

'use strict';

// --- State ---------------------------------------------------------------
const state = {
  pnlHistory: [],   // [{t: ISO string, v: number}]
  trades: [],
};

// --- DOM refs ------------------------------------------------------------
const $ = id => document.getElementById(id);

const el = {
  status:     $('market-status'),
  lastUpdate: $('last-update'),
  cash:       $('kpi-cash'),
  pnl:        $('kpi-pnl'),
  trades:     $('kpi-trades'),
  positions:  $('kpi-positions'),
  posBody:    $('positions-body'),
  signalsFeed:$('signals-feed'),
  tradesBody: $('trades-body'),
};

// --- Chart ---------------------------------------------------------------
const chartCtx = $('pnl-chart').getContext('2d');
const pnlChart = new Chart(chartCtx, {
  type: 'line',
  data: {
    labels: [],
    datasets: [{
      label: 'P&L cumulé ($)',
      data: [],
      borderColor: '#00ff88',
      backgroundColor: 'rgba(0,255,136,.08)',
      borderWidth: 2,
      pointRadius: 2,
      fill: true,
      tension: 0.4,
    }],
  },
  options: {
    responsive: true,
    maintainAspectRatio: true,
    plugins: { legend: { display: false } },
    scales: {
      x: { display: false },
      y: {
        ticks: { color: '#6b6b8a', font: { family: 'JetBrains Mono' } },
        grid:  { color: '#1e1e2e' },
      },
    },
  },
});

// --- Helpers -------------------------------------------------------------
function fmt(n, decimals = 2) {
  if (n == null) return '—';
  return Number(n).toLocaleString('fr-FR', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

function fmtDate(iso) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' });
}

function colorClass(n) {
  return n >= 0 ? 'pos' : 'neg';
}

function flash(el) {
  el.classList.remove('flash');
  void el.offsetWidth; // reflow
  el.classList.add('flash');
}

// --- Renderers -----------------------------------------------------------
function renderKPIs(portfolio) {
  const pnl = portfolio.total_pnl ?? 0;

  el.cash.textContent = fmt(portfolio.cash) + ' $';
  el.trades.textContent = portfolio.total_trades ?? 0;
  el.positions.textContent = portfolio.positions_count ?? 0;

  el.pnl.textContent = (pnl >= 0 ? '+' : '') + fmt(pnl) + ' $';
  el.pnl.className = 'kpi-value mono ' + colorClass(pnl);

  flash(el.cash);
  flash(el.pnl);
}

function renderPositions(portfolio) {
  const positions = portfolio.positions ?? {};
  const keys = Object.keys(positions);

  if (keys.length === 0) {
    el.posBody.innerHTML = '<tr><td colspan="5" class="empty">Aucune position ouverte</td></tr>';
    return;
  }

  el.posBody.innerHTML = keys.map(sym => {
    const pos = positions[sym];
    const current = null; // real-time price not in portfolio payload — show buy price only
    const pnl = null;
    return `<tr>
      <td><strong>${sym}</strong></td>
      <td>${fmt(pos.buy_price)} $</td>
      <td class="muted">—</td>
      <td class="muted">—</td>
      <td class="muted">—</td>
    </tr>`;
  }).join('');
}

function renderSignals(signals) {
  if (!signals || signals.length === 0) return;

  el.signalsFeed.innerHTML = [...signals].reverse().slice(0, 10).map(sig => {
    const cls = sig.signal === 'BUY' ? 'sig-buy' : sig.signal === 'SELL' ? 'sig-sell' : 'sig-hold';
    const ind = sig.indicators ?? {};
    return `<div class="signal-row">
      <span class="sig-badge ${cls}">${sig.signal}</span>
      <span class="sym">${sig.symbol}</span>
      <span class="price">${fmt(sig.price)} $</span>
      <span class="rsi">RSI ${fmt(ind.rsi, 1)}</span>
      <span class="rsi">SMA20 ${fmt(ind.sma20)}</span>
    </div>`;
  }).join('');
}

async function loadTrades() {
  try {
    const resp = await fetch('/api/trades');
    if (!resp.ok) return;
    state.trades = await resp.json();
    renderTrades();
    updateChart();
  } catch (_) {}
}

function renderTrades() {
  const trades = [...state.trades].reverse().slice(0, 50);
  if (trades.length === 0) {
    el.tradesBody.innerHTML = '<tr><td colspan="8" class="empty">Aucun trade enregistré</td></tr>';
    return;
  }
  el.tradesBody.innerHTML = trades.map(t => {
    const pnlCell = t.pnl != null
      ? `<span class="${colorClass(t.pnl)}">${t.pnl >= 0 ? '+' : ''}${fmt(t.pnl)} $</span>`
      : '<span class="muted">—</span>';
    const actionCls = t.action === 'BUY' ? 'pos' : 'neg';
    return `<tr>
      <td>${fmtDate(t.timestamp)}</td>
      <td><strong>${t.symbol}</strong></td>
      <td class="${actionCls}">${t.action}</td>
      <td>${fmt(t.price)} $</td>
      <td>${fmt(t.shares, 4)}</td>
      <td>${fmt(t.amount)} $</td>
      <td>${pnlCell}</td>
      <td style="max-width:200px;overflow:hidden;text-overflow:ellipsis;font-family:var(--font-ui)">${t.reason ?? '—'}</td>
    </tr>`;
  }).join('');
}

function updateChart() {
  // Build cumulative PnL from trades
  let cumulative = 0;
  const labels = [];
  const data = [];
  [...state.trades].forEach(t => {
    if (t.pnl != null) {
      cumulative += t.pnl;
      labels.push(fmtDate(t.timestamp));
      data.push(+cumulative.toFixed(2));
    }
  });

  // Always add current point
  if (labels.length === 0) {
    labels.push('Maintenant');
    data.push(0);
  }

  pnlChart.data.labels = labels;
  pnlChart.data.datasets[0].data = data;
  pnlChart.update('none');
}

// --- Market status -------------------------------------------------------
function updateMarketStatus() {
  const now = new Date();
  const et = new Date(now.toLocaleString('en-US', { timeZone: 'America/New_York' }));
  const day = et.getDay(); // 0=Sun, 6=Sat
  const hours = et.getHours() + et.getMinutes() / 60;
  const open = day >= 1 && day <= 5 && hours >= 9.5 && hours < 16;

  el.status.textContent = open ? '🟢 Marché ouvert' : '🔴 Marché fermé';
  el.status.className = 'badge ' + (open ? 'badge-green' : 'badge-red');
}

// --- WebSocket -----------------------------------------------------------
function connect() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws`);

  ws.onopen = () => console.log('[WS] Connected');

  ws.onmessage = event => {
    try {
      const msg = JSON.parse(event.data);
      if (msg.type === 'update') {
        renderKPIs(msg.portfolio);
        renderPositions(msg.portfolio);
        renderSignals(msg.signals);
        loadTrades(); // refresh trade list too
        el.lastUpdate.textContent = new Date().toLocaleTimeString('fr-FR');
      }
    } catch (e) {
      console.error('[WS] Parse error', e);
    }
  };

  ws.onclose = () => {
    console.warn('[WS] Disconnected — reconnecting in 3s…');
    setTimeout(connect, 3000);
  };

  ws.onerror = () => ws.close();
}

// --- Init ----------------------------------------------------------------
(async function init() {
  updateMarketStatus();
  setInterval(updateMarketStatus, 60_000);

  // Initial data load via REST
  try {
    const resp = await fetch('/api/portfolio');
    if (resp.ok) {
      const portfolio = await resp.json();
      renderKPIs(portfolio);
      renderPositions(portfolio);
    }
  } catch (_) {}

  await loadTrades();
  connect();
})();
