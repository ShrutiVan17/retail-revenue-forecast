// Dashboard for the retail revenue forecast. Reads data/dashboard.json written by the pipeline.

const C = {
  blue: "#257de0", orange: "#f47230", aqua: "#00b894", yellow: "#f2a600",
  magenta: "#ee7fac", green: "#008a17", violet: "#6a4ce2", red: "#ec4647",
  other: "#b4b9c1", muted: "#c9d3e0",
  ink: "#191919", ink2: "#666666", grid: "#e7e7e7", axis: "#c2c2c2",
  good: "#0aac23", serious: "#f18a59", critical: "#dc3c3d",
};
const SERIES = [C.blue, C.orange, C.aqua, C.yellow, C.magenta, C.green];
const charts = [];

const gbp = (v, d = 0) => v == null ? "–" : "£" + Number(v).toLocaleString("en-GB", { maximumFractionDigits: d, minimumFractionDigits: d });
const compact = v => {
  if (v == null) return "–";
  const a = Math.abs(v);
  if (a >= 1e6) return "£" + (v / 1e6).toFixed(2) + "M";
  if (a >= 1e3) return "£" + (v / 1e3).toFixed(0) + "K";
  return "£" + Math.round(v);
};
const pct = (v, d = 1) => v == null ? "–" : (v * 100).toFixed(d) + "%";
const signed = (v, d = 1) => v == null ? "" : (v >= 0 ? "+" : "") + (v * 100).toFixed(d) + "%";
const nice = s => s.replace(/_/g, " ").replace(/^\w/, c => c.toUpperCase());
const monthLabel = m => { const [y, mo] = m.split("-"); return new Date(+y, +mo - 1, 1).toLocaleString("en-GB", { month: "short", year: "2-digit" }); };
const dayLabel = d => new Date(d).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "2-digit" });

function base(extra = {}) {
  return Object.assign({
    animationDuration: 500,
    textStyle: { fontFamily: "Inter, Segoe UI, system-ui, sans-serif", color: C.ink2 },
    grid: { left: 8, right: 16, top: 34, bottom: 8, containLabel: true },
    tooltip: {
      trigger: "axis", backgroundColor: "#fff", borderColor: "rgba(11,11,11,0.12)",
      textStyle: { color: C.ink, fontSize: 12.5 }, axisPointer: { type: "line", lineStyle: { color: C.axis } },
    },
  }, extra);
}
const xCat = (data, fmt) => ({
  type: "category", data, axisLine: { lineStyle: { color: C.axis } }, axisTick: { show: false },
  axisLabel: { color: C.ink2, formatter: fmt, hideOverlap: true },
});
const yVal = fmt => ({
  type: "value", splitLine: { lineStyle: { color: C.grid } }, axisLine: { show: false },
  axisLabel: { color: C.ink2, formatter: fmt },
});

function mount(id, option) {
  const el = document.getElementById(id);
  const chart = echarts.init(el, null, { renderer: "svg" });
  chart.setOption(option);
  charts.push(chart);
  return chart;
}

function kpis(d) {
  const k = d.kpis;
  const tiles = [
    { label: "Revenue, last 12 months", value: compact(k.revenue_last_12m),
      sub: k.revenue_growth_12m == null ? "" : `<span class="delta ${k.revenue_growth_12m >= 0 ? "up" : "down"}">${k.revenue_growth_12m >= 0 ? "▲" : "▼"} ${signed(k.revenue_growth_12m)}</span> vs prior 12 months`, accent: C.blue },
    { label: "Forecast, next 12 weeks", value: compact(k.forecast_next_12w),
      sub: `80% range ${compact(k.forecast_low)} – ${compact(k.forecast_high)}`, accent: C.orange },
    { label: "Forecast vs same weeks last year", value: signed(k.forecast_vs_last_year),
      sub: "Based on the forecast mid-point", accent: C.aqua },
    { label: "Forecast error (WAPE)", value: pct(k.forecast_wape),
      sub: `${nice(k.forecast_model)}, 8 backtests`, accent: C.violet },
    { label: "Revenue at risk, next 90 days", value: compact(k.revenue_at_risk_90d),
      sub: `${k.customers_high_risk.toLocaleString()} high-risk of ${k.customers_scored.toLocaleString()} customers`, accent: C.critical },
    { label: "Churn model ROC-AUC", value: k.churn_auc.toFixed(2),
      sub: `${nice(k.churn_model)}, out-of-time test`, accent: C.green },
  ];
  document.getElementById("kpis").innerHTML = tiles.map(t => `
    <div class="kpi" style="--accent:${t.accent}">
      <div class="label">${t.label}</div>
      <div class="value">${t.value}</div>
      <div class="sub">${t.sub}</div>
    </div>`).join("");
}

function forecastChart(d) {
  const w = d.weekly;
  const weeks = w.weeks.concat(w.fc_weeks);
  const pad = n => Array(n).fill(null);
  const actual = w.actual.concat(pad(w.fc_weeks.length));
  // join the forecast line to the last actual so there is no gap
  const fc = pad(w.weeks.length - 1).concat([w.actual[w.actual.length - 1]], w.forecast);
  const lower = pad(w.weeks.length).concat(w.lower);
  const band = pad(w.weeks.length).concat(w.upper.map((u, i) => u - w.lower[i]));
  const startPct = Math.max(0, 100 - (60 / weeks.length) * 100);

  mount("chart-forecast", base({
    legend: { top: 0, left: 0, itemWidth: 18, itemHeight: 3, textStyle: { color: C.ink2 },
      data: ["Actual", "Forecast", "80% range"] },
    grid: { left: 8, right: 16, top: 34, bottom: 46, containLabel: true },
    tooltip: Object.assign(base().tooltip, {
      formatter: ps => {
        const wk = ps[0].axisValue;
        const lines = [`<b>Week ending ${dayLabel(wk)}</b>`];
        const i = weeks.indexOf(wk);
        if (actual[i] != null) lines.push(`<span style="color:${C.blue}">●</span> Actual ${gbp(actual[i])}`);
        if (i >= w.weeks.length) {
          const j = i - w.weeks.length;
          lines.push(`<span style="color:${C.orange}">●</span> Forecast ${gbp(w.forecast[j])}`);
          lines.push(`Range ${gbp(w.lower[j])} – ${gbp(w.upper[j])}`);
        }
        return lines.join("<br>");
      },
    }),
    xAxis: xCat(weeks, v => dayLabel(v)),
    yAxis: yVal(compact),
    dataZoom: [{ type: "slider", start: startPct, end: 100, height: 22, bottom: 8, borderColor: C.grid,
      fillerColor: "rgba(37,125,224,0.12)", handleStyle: { color: C.blue }, labelFormatter: (_, v) => dayLabel(v) },
      { type: "inside", start: startPct, end: 100 }],
    series: [
      { name: "lower", type: "line", data: lower, stack: "band", symbol: "none", lineStyle: { opacity: 0 }, tooltip: { show: false } },
      { name: "80% range", type: "line", data: band, stack: "band", symbol: "none", lineStyle: { opacity: 0 },
        areaStyle: { color: "rgba(244,114,48,0.18)" }, itemStyle: { color: "rgba(244,114,48,0.35)" } },
      { name: "Actual", type: "line", data: actual, symbol: "none", lineStyle: { width: 2, color: C.blue }, itemStyle: { color: C.blue } },
      { name: "Forecast", type: "line", data: fc, symbol: "circle", symbolSize: 6, showSymbol: false,
        lineStyle: { width: 2, type: "dashed", color: C.orange }, itemStyle: { color: C.orange },
        markLine: { silent: true, symbol: "none", lineStyle: { color: C.axis, type: "solid" },
          label: { formatter: "Forecast starts", color: C.ink2, position: "insideEndTop" },
          data: [{ xAxis: w.weeks[w.weeks.length - 1] }] } },
    ],
  }));
}

function modelCharts(d) {
  const models = d.backtest.models.slice().reverse();
  const best = d.kpis.forecast_model;
  mount("chart-models", base({
    grid: { left: 8, right: 54, top: 8, bottom: 4, containLabel: true },
    tooltip: { trigger: "item", formatter: p => `<b>${nice(p.name)}</b><br>WAPE ${pct(p.value)}` },
    xAxis: Object.assign(yVal(v => pct(v, 0)), { splitNumber: 3 }),
    yAxis: { type: "category", data: models.map(m => m.model), axisTick: { show: false },
      axisLine: { lineStyle: { color: C.axis } }, axisLabel: { color: C.ink, formatter: nice } },
    series: [{ type: "bar", barWidth: 16, data: models.map(m => ({ value: m.wape,
      itemStyle: { color: m.model === best ? C.blue : C.muted, borderRadius: [0, 4, 4, 0] } })),
      label: { show: true, position: "right", color: C.ink, formatter: p => pct(p.value) } }],
  }));

  const b = d.backtest;
  mount("chart-backtest", base({
    legend: { top: 0, left: 0, itemWidth: 14, itemHeight: 3, textStyle: { color: C.ink2, fontSize: 11.5 } },
    grid: { left: 8, right: 10, top: 28, bottom: 4, containLabel: true },
    tooltip: Object.assign(base().tooltip, { valueFormatter: v => gbp(v) }),
    xAxis: xCat(b.best_weeks, v => dayLabel(v)),
    yAxis: yVal(compact),
    series: [
      { name: "Actual", type: "line", data: b.best_actual, symbol: "none", lineStyle: { width: 2, color: C.blue }, itemStyle: { color: C.blue } },
      { name: "Backtest prediction", type: "line", data: b.best_predicted, symbol: "circle", symbolSize: 5,
        lineStyle: { width: 2, color: C.orange, type: "dashed" }, itemStyle: { color: C.orange } },
    ],
  }));
}

function salesCharts(d) {
  const m = d.monthly;
  const months = m.months;
  const names = m.countries.filter(c => c !== "Other").concat(m.countries.includes("Other") ? ["Other"] : []);
  mount("chart-country", base({
    legend: { top: 0, left: 0, itemWidth: 12, itemHeight: 12, textStyle: { color: C.ink2 } },
    grid: { left: 8, right: 10, top: 40, bottom: 4, containLabel: true },
    tooltip: Object.assign(base().tooltip, { axisPointer: { type: "shadow" }, valueFormatter: v => gbp(v) }),
    xAxis: xCat(months, monthLabel),
    yAxis: yVal(compact),
    series: names.map((c, i) => ({
      name: c, type: "bar", stack: "rev", data: m.by_country[c], barMaxWidth: 26,
      itemStyle: { color: c === "Other" ? C.other : SERIES[i % SERIES.length], borderColor: "#fff", borderWidth: 1,
        borderRadius: i === names.length - 1 ? [4, 4, 0, 0] : 0 },
      emphasis: { focus: "series" },
    })),
  }));

  const p = d.products;
  mount("chart-products", base({
    grid: { left: 8, right: 58, top: 4, bottom: 4, containLabel: true },
    tooltip: { trigger: "item", formatter: x => `<b>${x.name}</b><br>${gbp(x.value)}` },
    xAxis: Object.assign(yVal(compact), { splitNumber: 3 }),
    yAxis: { type: "category", data: p.names, axisTick: { show: false }, axisLine: { lineStyle: { color: C.axis } },
      axisLabel: { color: C.ink, width: 190, overflow: "truncate" } },
    series: [{ type: "bar", barWidth: 13, data: p.revenue,
      itemStyle: { color: C.blue, borderRadius: [0, 4, 4, 0] },
      label: { show: true, position: "right", color: C.ink2, formatter: x => compact(x.value) } }],
  }));

  const small = (id, data, color, fmt, kind) => mount(id, base({
    grid: { left: 8, right: 10, top: 12, bottom: 4, containLabel: true },
    tooltip: Object.assign(base().tooltip, { valueFormatter: fmt, axisPointer: { type: kind === "bar" ? "shadow" : "line" } }),
    xAxis: xCat(months, monthLabel),
    yAxis: Object.assign(yVal(fmt), { splitNumber: 3, scale: kind !== "bar" }),
    series: [kind === "bar"
      ? { type: "bar", data, barMaxWidth: 16, itemStyle: { color, borderRadius: [4, 4, 0, 0] } }
      : { type: "line", data, symbol: "circle", symbolSize: 5, showSymbol: false, lineStyle: { width: 2, color }, itemStyle: { color } }],
  }));
  small("chart-orders", m.orders, C.blue, v => Number(v).toLocaleString(), "bar");
  small("chart-aov", m.aov, C.violet, v => gbp(v), "line");
  small("chart-returns", m.return_rate, C.red, v => pct(v), "line");
}

function churnCharts(d) {
  const ch = d.churn;
  const colors = { Low: C.good, Medium: C.serious, High: C.critical };
  mount("chart-bands", base({
    grid: { left: 8, right: 10, top: 22, bottom: 4, containLabel: true },
    tooltip: { trigger: "item", formatter: p => `<b>${p.name} risk</b><br>${p.value.toLocaleString()} customers<br>` +
      `${gbp(ch.bands.revenue_at_risk[p.dataIndex])} at risk` },
    xAxis: xCat(ch.bands.labels, v => v + " risk"),
    yAxis: Object.assign(yVal(v => v), { splitNumber: 3 }),
    series: [{ type: "bar", barWidth: 42, data: ch.bands.customers.map((v, i) => ({ value: v,
      itemStyle: { color: colors[ch.bands.labels[i]], borderRadius: [4, 4, 0, 0] } })),
      label: { show: true, position: "top", color: C.ink, formatter: p => p.value.toLocaleString() } }],
  }));
  document.getElementById("band-legend").innerHTML =
    "<span>Low: under 40%</span><span>Medium: 40–70%</span><span>High: over 70%</span>";

  const cr = ch.country_risk;
  mount("chart-country-risk", base({
    grid: { left: 8, right: 58, top: 4, bottom: 4, containLabel: true },
    tooltip: { trigger: "item", formatter: x => `<b>${x.name}</b><br>${gbp(x.value)} at risk` },
    xAxis: Object.assign(yVal(compact), { splitNumber: 3 }),
    yAxis: { type: "category", data: cr.countries, axisTick: { show: false }, axisLine: { lineStyle: { color: C.axis } },
      axisLabel: { color: C.ink } },
    series: [{ type: "bar", barWidth: 14, data: cr.revenue_at_risk,
      itemStyle: { color: C.critical, borderRadius: [0, 4, 4, 0] },
      label: { show: true, position: "right", color: C.ink2, formatter: x => compact(x.value) } }],
  }));

  const best = d.kpis.churn_model;
  document.getElementById("churn-metrics").innerHTML = `
    <tr><th>Model</th><th class="num">ROC-AUC</th><th class="num">PR-AUC</th><th class="num">Precision, top 20%</th></tr>` +
    ch.metrics.map(r => `<tr class="${r.model === best ? "best" : ""}"><td>${nice(r.model)}${r.model === best ? " ✓" : ""}</td>
      <td class="num">${r.roc_auc.toFixed(3)}</td><td class="num">${r.pr_auc.toFixed(3)}</td>
      <td class="num">${pct(r.precision_top_20pct, 0)}</td></tr>`).join("") +
    `<tr><td colspan="4" class="hint">Base churn rate ${pct(ch.metrics[0].churn_rate, 0)} across ${ch.metrics[0].n_test_customers.toLocaleString()} test customers.</td></tr>`;

  const maxRisk = Math.max(...ch.top_customers.map(c => c.revenue_at_risk));
  document.getElementById("top-customers").innerHTML = `
    <tr><th>Customer</th><th>Country</th><th class="num">Days since last order</th><th class="num">Orders</th>
    <th class="num">Churn probability</th><th>Risk</th><th class="num">Revenue at risk (90 days)</th></tr>` +
    ch.top_customers.map(c => {
      const band = c.probability > 0.7 ? "High" : c.probability > 0.4 ? "Medium" : "Low";
      return `<tr><td>#${c.customer_id}</td><td>${c.country}</td><td class="num">${c.recency_days}</td>
        <td class="num">${c.orders}</td><td class="num">${pct(c.probability, 0)}</td>
        <td><span class="pill ${band}">${band}</span></td>
        <td class="num"><div class="bar-cell">${gbp(c.revenue_at_risk)}<div class="track"><div class="fill" style="width:${(c.revenue_at_risk / maxRisk * 100).toFixed(0)}%"></div></div></div></td></tr>`;
    }).join("");
}

// --- Ask the data: small TF-IDF search over the pipeline's notes ---
const STOP = new Set("a an the in on of for to and or is was were did do does what why how which who when much many by with about vs versus than me show tell".split(" "));
const tokenize = s => s.toLowerCase().replace(/[^a-z0-9£\- ]/g, " ").split(/\s+/).filter(t => t && !STOP.has(t));

function buildIndex(notes) {
  const docs = notes.map(n => tokenize(n.title + " " + n.text));
  const df = {};
  docs.forEach(toks => new Set(toks).forEach(t => (df[t] = (df[t] || 0) + 1)));
  const idf = t => Math.log((1 + docs.length) / (1 + (df[t] || 0))) + 1;
  return q => {
    const qt = tokenize(q);
    return notes.map((n, i) => {
      const tf = {};
      docs[i].forEach(t => (tf[t] = (tf[t] || 0) + 1));
      const score = qt.reduce((s, t) => s + (tf[t] ? (1 + Math.log(tf[t])) * idf(t) : 0), 0);
      return { note: n, score };
    }).filter(r => r.score > 0).sort((a, b) => b.score - a.score).slice(0, 2);
  };
}

function askBox(d) {
  const search = buildIndex(d.notes);
  const months = d.notes.filter(n => n.id.startsWith("month-")).map(n => n.title.replace(" revenue", ""));
  const examples = ["What is the forecast for next quarter?", "Which customers might churn?"]
    .concat(months.length > 14 ? [`Why did revenue change in ${months[13]}?`, `How did sales do in ${months[months.length - 3]}?`] : []);
  const out = document.getElementById("ask-answer");
  const run = q => {
    const hits = search(q);
    out.innerHTML = hits.length
      ? hits.map(h => `<div class="note"><h4>${h.note.title}</h4>${h.note.text}</div>`).join("")
      : "<p>Nothing in the notes matches that. Try a month and year, the forecast, or churn.</p>";
  };
  document.getElementById("ask-chips").innerHTML = examples.map(e => `<button type="button">${e}</button>`).join("");
  document.querySelectorAll("#ask-chips button").forEach(b => b.addEventListener("click", () => {
    document.getElementById("ask-input").value = b.textContent; run(b.textContent);
  }));
  document.getElementById("ask-form").addEventListener("submit", e => {
    e.preventDefault();
    const q = document.getElementById("ask-input").value.trim();
    if (q) run(q);
  });
}

async function init() {
  const res = await fetch("data/dashboard.json", { cache: "no-store" });
  const d = await res.json();
  const meta = d.meta;
  document.getElementById("subtitle").textContent =
    `${meta.source} · ${meta.data_from} to ${meta.data_to} · ${meta.rows.toLocaleString()} transaction lines`;
  document.getElementById("footer-meta").textContent = `Last refreshed ${meta.generated_at}.`;
  document.getElementById("demo-banner").hidden = !meta.demo;

  kpis(d);
  forecastChart(d);
  modelCharts(d);
  salesCharts(d);
  churnCharts(d);
  askBox(d);
  window.addEventListener("resize", () => charts.forEach(c => c.resize()));
}

init().catch(err => {
  document.getElementById("subtitle").textContent = "Could not load data/dashboard.json. Run the pipeline first.";
  console.error(err);
});
