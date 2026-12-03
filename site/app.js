// Revenue outlook page. Everything is drawn from data/dashboard.json, written by the pipeline.

const INK = "#1d1b18", INK2 = "#5f5a52", RULE = "#d9d3c8", PAPER = "#f6f3ee";
const BLUE = ["#cce3fd", "#84b9f3", "#338ced", "#1757ac", "#0e3d7e"];
const UP = "#338ced", DOWN = "#e2591f", TOTAL = "#3b3732";
const HEAT = ["#efe9df", "#b6d5f8", "#519ced", "#1b64be", "#0e3d7e"];
const RISK = ["#efe3d3", "#f2a46f", "#e2591f", "#8f2a12"];
const charts = [];

const gbp = v => v == null ? "–" : "£" + Math.round(v).toLocaleString("en-GB");
const short = v => {
  if (v == null) return "–";
  const a = Math.abs(v), s = v < 0 ? "−" : "";
  if (a >= 1e6) return s + "£" + (a / 1e6).toFixed(2) + "M";
  if (a >= 1e3) return s + "£" + Math.round(a / 1e3) + "K";
  return s + "£" + Math.round(a);
};
const signedShort = v => (v >= 0 ? "+" : "") + short(v);
const pct = (v, d = 1) => v == null ? "–" : (v * 100).toFixed(d) + "%";
const signedPct = (v, d = 1) => (v >= 0 ? "+" : "−") + Math.abs(v * 100).toFixed(d) + "%";
const nice = s => s.replace(/_/g, " ").replace(/^\w/, c => c.toUpperCase());
// parse "YYYY-MM-DD" as a local date; new Date("2011-12-04") would be UTC and shift a day west of London
const local = s => { const [y, m, d] = String(s).slice(0, 10).split("-").map(Number); return new Date(y, m - 1, d || 1); };
const date = (d, o = { day: "numeric", month: "short", year: "2-digit" }) => local(d).toLocaleDateString("en-GB", o);
const monthName = m => { const [y, mo] = m.split("-"); return new Date(+y, +mo - 1, 1).toLocaleString("en-GB", { month: "long", year: "numeric" }); };
const $ = id => document.getElementById(id);

const font = { fontFamily: "IBM Plex Sans, Segoe UI, sans-serif", color: INK2, fontSize: 12 };
const tip = (extra = {}) => Object.assign({
  backgroundColor: "#fffdf9", borderColor: INK, borderWidth: 1, padding: [8, 10],
  textStyle: { color: INK, fontSize: 12.5, fontFamily: font.fontFamily }, extraCssText: "border-radius:0;box-shadow:none",
}, extra);
const axisX = (o = {}) => Object.assign({ axisLine: { lineStyle: { color: INK } }, axisTick: { show: false },
  axisLabel: { color: INK2, hideOverlap: true }, splitLine: { show: false } }, o);
const axisY = (o = {}) => Object.assign({ type: "value", axisLine: { show: false }, axisTick: { show: false },
  axisLabel: { color: INK2 }, splitLine: { lineStyle: { color: RULE, type: [2, 3] } } }, o);

function mount(id, option) {
  const c = echarts.init($(id), null, { renderer: "svg" });
  c.setOption(Object.assign({ textStyle: font, animationDuration: 600 }, option));
  charts.push(c);
  return c;
}

// ---------- masthead ----------
function masthead(d) {
  const k = d.kpis, m = d.meta;
  $("source-line").textContent = `${m.source} · ${m.data_from} – ${m.data_to}`;
  $("headline").innerHTML = `<em>${short(k.forecast_next_12w)}</em> expected over the next 12 weeks`;
  const vs = k.forecast_vs_last_year;
  $("dek").textContent =
    `That is ${vs >= 0 ? "up" : "down"} ${pct(Math.abs(vs))} on the same weeks a year earlier. ` +
    `Eight times out of ten the real figure should land between ${short(k.forecast_low)} and ${short(k.forecast_high)}. ` +
    `Meanwhile ${k.customers_high_risk.toLocaleString()} customers look likely to stop ordering, taking about ${short(k.revenue_at_risk_90d)} with them.`;
  const g = k.revenue_growth_12m;
  const items = [
    ["Revenue, last 12 months", short(k.revenue_last_12m), g == null ? "" : `<small class="${g >= 0 ? "up" : "down"}">${signedPct(g)}</small>`],
    ["Orders, last 12 months", k.orders_last_12m.toLocaleString(), `<small>${k.active_customers_12m.toLocaleString()} customers</small>`],
    ["Forecast miss (WAPE)", pct(k.forecast_wape), `<small>${nice(k.forecast_model).toLowerCase()}</small>`],
    ["Revenue at risk, 90 days", short(k.revenue_at_risk_90d), ""],
    ["Churn model ROC-AUC", k.churn_auc.toFixed(2), `<small>out-of-time</small>`],
  ];
  $("ticker").innerHTML = items.map(([t, v, s]) => `<div><dt>${t}</dt><dd>${v}${s}</dd></div>`).join("");
}

// ---------- 01 forecast fan ----------
function fan(d) {
  const w = d.weekly, n = w.weeks.length, h = w.fc_weeks.length;
  const x = w.weeks.concat(w.fc_weeks);
  const pad = k => Array(k).fill(null);
  const lastActual = w.actual[n - 1];
  const actual = w.actual.concat(pad(h));
  const mid = pad(n - 1).concat([lastActual], w.forecast);
  // stacked bands: base, lower 80->50, 50 band, upper 50->80 (the first point pins the fan to the last actual)
  const at = (arr, i) => (i === 0 ? lastActual : arr[i - 1]);
  const idx = [...Array(h + 1).keys()];
  const base = pad(n - 1).concat(idx.map(i => at(w.lower, i)));
  const lo = pad(n - 1).concat(idx.map(i => at(w.lower_50, i) - at(w.lower, i)));
  const m50 = pad(n - 1).concat(idx.map(i => at(w.upper_50, i) - at(w.lower_50, i)));
  const hi = pad(n - 1).concat(idx.map(i => at(w.upper, i) - at(w.upper_50, i)));
  const band = (name, data, color) => ({ name, type: "line", stack: "fan", data, symbol: "none", silent: true,
    lineStyle: { width: 0 }, areaStyle: color ? { color, opacity: 1 } : undefined, tooltip: { show: false } });

  const peakI = w.actual.indexOf(Math.max(...w.actual));
  const start = Math.max(0, 100 - (64 / x.length) * 100);

  mount("chart-fan", {
    grid: { left: 6, right: 20, top: 30, bottom: 56, containLabel: true },
    tooltip: tip({ trigger: "axis", axisPointer: { type: "line", lineStyle: { color: INK, type: [3, 3] } },
      formatter: ps => {
        const i = ps[0].dataIndex, out = [`<b>Week ending ${date(x[i])}</b>`];
        if (i < n) out.push(`Actual ${gbp(w.actual[i])}`);
        if (i >= n) {
          const j = i - n;
          out.push(`Forecast ${gbp(w.forecast[j])}`, `Likely ${short(w.lower_50[j])} – ${short(w.upper_50[j])}`,
            `Possible ${short(w.lower[j])} – ${short(w.upper[j])}`);
        }
        return out.join("<br>");
      } }),
    xAxis: axisX({ type: "category", data: x, boundaryGap: false, axisLabel: { color: INK2, formatter: v => date(v, { month: "short", year: "2-digit" }), hideOverlap: true } }),
    yAxis: axisY({ axisLabel: { color: INK2, formatter: short } }),
    dataZoom: [{ type: "slider", start, end: 100, height: 20, bottom: 10, borderColor: RULE, backgroundColor: "transparent",
      fillerColor: "rgba(23,87,172,0.08)", dataBackground: { lineStyle: { color: INK2 }, areaStyle: { color: "#e6e0d5" } },
      handleStyle: { color: INK }, moveHandleSize: 0, labelFormatter: (_, v) => date(v), textStyle: { color: INK2 } },
      { type: "inside", start, end: 100, zoomOnMouseWheel: false, moveOnMouseMove: true, moveOnMouseWheel: false }],
    series: [
      band("base", base, null),
      band("lo", lo, BLUE[0]),
      band("mid", m50, BLUE[1]),
      band("hi", hi, BLUE[0]),
      { name: "Actual", type: "line", data: actual, symbol: "none", lineStyle: { color: INK, width: 1.8 },
        markPoint: { symbol: "circle", symbolSize: 7, itemStyle: { color: INK },
          label: { position: "left", color: INK, fontSize: 12, fontWeight: 600, distance: 8,
            formatter: () => `Best week ${short(w.actual[peakI])}` },
          data: [{ coord: [x[peakI], w.actual[peakI]] }] },
        markLine: { silent: true, symbol: "none", lineStyle: { color: INK2, type: [4, 4] },
          label: { formatter: "forecast →", position: "insideEndTop", color: INK2, fontSize: 11.5 },
          data: [{ xAxis: x[n - 1] }] } },
      { name: "Forecast", type: "line", data: mid, symbol: "none", lineStyle: { color: BLUE[3], width: 2, type: [6, 4] } },
    ],
  });

  const ms = d.backtest.models, best = ms[0], naive = ms.find(m => m.model === "seasonal_naive");
  const lowJ = w.forecast.indexOf(Math.min(...w.forecast));
  const lowMonth = local(w.fc_weeks[lowJ]).getMonth();
  $("h-outlook").textContent = (lowMonth === 11 || lowMonth === 0) && lowJ < h - 1
    ? `The quiet weeks after Christmas pull the quarter down before sales pick up again`
    : `Weekly revenue is expected to average ${short(w.forecast.reduce((s, v) => s + v, 0) / h)} over the next quarter`;
  $("p-models").textContent = naive && best.model !== "seasonal_naive"
    ? `${nice(best.model)} beat the other three models, but only by ${((naive.wape - best.wape) * 100).toFixed(1)} points against simply repeating last year. Worth knowing before trusting any single week.`
    : `${nice(best.model)} had the lowest error of the four models tested.`;

  const rows = ms.slice().reverse();
  mount("chart-models", {
    grid: { left: 4, right: 50, top: 4, bottom: 4, containLabel: true },
    tooltip: tip({ trigger: "item", formatter: p => `<b>${nice(rows[p.dataIndex].model)}</b><br>WAPE ${pct(rows[p.dataIndex].wape)}` }),
    xAxis: axisY({ max: v => Math.ceil(v.max * 10 + 0.5) / 10, splitNumber: 2, axisLabel: { color: INK2, formatter: v => pct(v, 0) } }),
    yAxis: axisX({ type: "category", data: rows.map(r => nice(r.model)), axisLine: { show: false }, axisLabel: { color: INK } }),
    series: [
      { type: "bar", barWidth: 2, data: rows.map(r => ({ value: r.wape, itemStyle: { color: r.model === best.model ? BLUE[3] : "#b9b2a6" } })), silent: true },
      { type: "scatter", symbolSize: 11, data: rows.map(r => ({ value: r.wape, itemStyle: { color: r.model === best.model ? BLUE[3] : "#b9b2a6" } })),
        label: { show: true, position: "right", color: INK, fontFamily: "IBM Plex Mono", formatter: p => pct(p.value) } },
    ],
  });
}

// ---------- 02 bridge + pareto ----------
function bridge(d) {
  const b = d.bridge;
  const labels = ["Previous 12 months"].concat(b.steps.map(s => s.label), ["Last 12 months"]);
  const base = [null], pos = [null], neg = [null];
  let run = b.start;
  b.steps.forEach(s => {
    if (s.value >= 0) { base.push(run); pos.push(s.value); neg.push(null); run += s.value; }
    else { run += s.value; base.push(run); neg.push(-s.value); pos.push(null); }
  });
  base.push(null); pos.push(null); neg.push(null);
  const totals = [b.start].concat(b.steps.map(() => null), [b.end]);
  const lo = Math.min(b.start, b.end, ...base.filter(v => v != null));
  const axisMin = Math.floor(lo * 0.9 / 1e5) * 1e5;

  const change = b.end - b.start, top = b.steps[0];
  $("h-bridge").textContent = `Revenue ${change >= 0 ? "grew" : "fell"} ${short(Math.abs(change))} in a year, and ${top.label} ${top.value >= 0 ? "added" : "lost"} the most`;
  $("n-bridge").textContent = `Product revenue, last 12 months against the 12 before. The axis starts at ${short(axisMin)} so the country steps are visible.`;

  mount("chart-bridge", {
    grid: { left: 4, right: 10, top: 26, bottom: 4, containLabel: true },
    tooltip: tip({ trigger: "item", formatter: p => {
      const i = p.dataIndex;
      if (i === 0 || i === labels.length - 1) return `<b>${labels[i]}</b><br>${gbp(totals[i])}`;
      return `<b>${labels[i]}</b><br>${signedShort(b.steps[i - 1].value)}`;
    } }),
    xAxis: axisX({ type: "category", data: labels, axisLabel: { color: INK, interval: 0, width: 64, overflow: "break", fontSize: 11, lineHeight: 13 } }),
    yAxis: axisY({ min: axisMin, axisLabel: { color: INK2, formatter: short } }),
    series: [
      { type: "bar", stack: "w", data: base, itemStyle: { color: "transparent" }, silent: true, barWidth: "56%" },
      { type: "bar", stack: "w", data: pos, itemStyle: { color: UP },
        label: { show: true, position: "top", color: INK, fontFamily: "IBM Plex Mono", fontSize: 11.5, formatter: p => signedShort(p.value) } },
      { type: "bar", stack: "w", data: neg, itemStyle: { color: DOWN },
        label: { show: true, position: "bottom", color: INK, fontFamily: "IBM Plex Mono", fontSize: 11.5, formatter: p => signedShort(-p.value) } },
      { type: "bar", barGap: "-100%", barWidth: "56%", data: totals, itemStyle: { color: TOTAL },
        label: { show: true, position: "top", color: INK, fontFamily: "IBM Plex Mono", fontSize: 11.5, formatter: p => short(p.value) } },
    ],
  });
}

function pareto(d) {
  const p = d.pareto;
  const pts = p.x.map((x, i) => [x, p.y[i]]);
  const cross = t => (pts.find(q => q[1] >= t) || pts[pts.length - 1])[0];
  const xA = cross(0.8), xB = cross(0.95);
  const c = p.abc_counts;
  $("h-pareto").textContent = `${c.A.toLocaleString()} of ${p.n_products.toLocaleString()} products (${pct(c.A / p.n_products, 0)}) earn 80% of the revenue`;

  const zone = (from, to, name, color) => [{ xAxis: from, name, itemStyle: { color } }, { xAxis: to }];
  mount("chart-pareto", {
    grid: { left: 4, right: 18, top: 26, bottom: 30, containLabel: true },
    tooltip: tip({ trigger: "axis", axisPointer: { type: "line", lineStyle: { color: INK, type: [3, 3] } },
      formatter: ps => `Top ${pct(ps[0].value[0], 0)} of products<br><b>${pct(ps[0].value[1], 0)} of revenue</b>` }),
    xAxis: axisX({ type: "value", min: 0, max: 1, name: "share of products, best sellers first", nameLocation: "middle", nameGap: 26,
      nameTextStyle: { color: INK2 }, axisLabel: { color: INK2, formatter: v => pct(v, 0) } }),
    yAxis: axisY({ min: 0, max: 1, axisLabel: { color: INK2, formatter: v => pct(v, 0) } }),
    series: [{
      type: "line", data: pts, symbol: "none", lineStyle: { color: INK, width: 2 },
      areaStyle: { color: "rgba(23,87,172,0.10)" },
      markArea: { silent: true, label: { position: "insideTop", color: INK, fontFamily: "Fraunces", fontSize: 18 },
        data: [zone(0, xA, "A", "rgba(23,87,172,0.12)"), zone(xA, xB, "B", "rgba(23,87,172,0.05)"), zone(xB, 1, "C", "rgba(0,0,0,0)")] },
      markPoint: { symbol: "circle", symbolSize: 8, itemStyle: { color: DOWN },
        label: { position: "right", color: INK, fontSize: 12, fontWeight: 600, distance: 8,
          formatter: () => `Top 20% → ${pct(p.top20_share, 0)} of revenue` },
        data: [{ coord: [0.2, p.top20_share] }] },
    }],
  });
}

// ---------- 03 calendar + hours ----------
function calendar(d) {
  const data = d.calendar;
  const vals = data.map(r => r[1]).sort((a, b) => a - b);
  const vmax = vals[Math.floor(vals.length * 0.97)];
  const first = data[0][0], last = data[data.length - 1][0];
  const y0 = +first.slice(0, 4);
  const ranges = [[first, `${y0 + 1}-11-30`], [`${y0 + 1}-12-01`, last]];

  const monthly = {};
  data.forEach(([dt, v]) => { const m = dt.slice(0, 7); monthly[m] = (monthly[m] || 0) + v; });
  const full = Object.entries(monthly).filter(([m]) => m !== last.slice(0, 7) && m !== first.slice(0, 7));
  const topMonths = full.sort((a, b) => b[1] - a[1]).slice(0, 5);
  $("h-calendar").textContent = `Orders build from September and peak in ${monthName(topMonths[0][0]).split(" ")[0]}, then stop dead over Christmas`;
  $("list-months").innerHTML = topMonths.map(([m, v]) => `<li><span>${monthName(m)}</span><span>${short(v)}</span></li>`).join("");

  mount("chart-calendar", {
    tooltip: tip({ formatter: p => `<b>${date(p.value[0], { weekday: "short", day: "numeric", month: "short", year: "numeric" })}</b><br>${gbp(p.value[1])}` }),
    visualMap: { min: 0, max: vmax, calculable: false, orient: "horizontal", right: 0, top: 0, itemWidth: 10, itemHeight: 120,
      text: ["more", "less"], textStyle: { color: INK2 }, inRange: { color: HEAT } },
    calendar: ranges.map((r, i) => ({
      range: r, top: 40 + i * 125, left: 70, right: 10, cellSize: ["auto", 14],
      itemStyle: { color: "#ebe5da", borderColor: PAPER, borderWidth: 2 },
      splitLine: { lineStyle: { color: INK, width: 1 } },
      dayLabel: { firstDay: 1, nameMap: ["S", "M", "T", "W", "T", "F", "S"], color: INK2, fontSize: 10.5 },
      monthLabel: { color: INK2, fontSize: 11.5 },
      yearLabel: { show: true, position: "left", color: INK, fontFamily: "Fraunces", fontSize: 14,
        formatter: () => `${r[0].slice(0, 4)}–${r[1].slice(2, 4)}` },
    })),
    series: ranges.map((r, i) => ({ type: "heatmap", coordinateSystem: "calendar", calendarIndex: i,
      data: data.filter(([dt]) => dt >= r[0] && dt <= r[1]) })),
  });
}

function hours(d) {
  const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const cells = d.weekday_hour;
  const max = Math.max(...cells.map(c => c[2]));
  const peak = cells.find(c => c[2] === max);
  const sat = cells.filter(c => c[1] === 5).reduce((s, c) => s + c[2], 0);
  $("h-hours").textContent = `Most orders arrive on ${["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"][peak[1]]} around ${peak[0]}:00${sat === 0 ? ", and the shop takes no orders on Saturdays" : ""}`;
  mount("chart-hours", {
    grid: { left: 4, right: 10, top: 6, bottom: 4, containLabel: true },
    tooltip: tip({ formatter: p => `<b>${days[p.value[1]]} ${d.hours[p.value[0]]}:00</b><br>${p.value[2].toLocaleString()} orders` }),
    visualMap: { show: false, min: 0, max, inRange: { color: HEAT } },
    xAxis: axisX({ type: "category", data: d.hours, axisLine: { show: false }, axisLabel: { color: INK2, formatter: v => v + ":00" } }),
    yAxis: axisX({ type: "category", data: [0, 1, 2, 3, 4, 5, 6], inverse: true, axisLine: { show: false }, axisLabel: { color: INK, formatter: v => days[v] } }),
    series: [{ type: "heatmap",
      data: cells.map(c => ({ value: [d.hours.indexOf(c[0]), c[1], c[2]], label: { color: c[2] / max > 0.55 ? "#fff" : INK } })),
      itemStyle: { borderColor: PAPER, borderWidth: 3 },
      label: { show: true, fontSize: 10.5, fontFamily: "IBM Plex Mono", formatter: p => (p.value[2] ? p.value[2] : "") },
      emphasis: { itemStyle: { borderColor: INK, borderWidth: 1 } } }],
  });
}

// ---------- 04 risk map + cohorts ----------
function riskMap(d) {
  const pts = d.risk_map.filter(r => r[1] > 0);
  const k = d.kpis;
  $("h-risk").textContent = `${k.customers_high_risk.toLocaleString()} customers worth ${short(k.revenue_at_risk_90d)} in the next 90 days are drifting away`;
  const spends = pts.map(p => p[1]).sort((a, b) => a - b);
  const medSpend = spends[Math.floor(spends.length / 2)];
  const xMax = Math.ceil(Math.max(...pts.map(p => p[0])) / 30) * 30;
  mount("chart-risk", {
    grid: { left: 4, right: 14, top: 40, bottom: 34, containLabel: true },
    tooltip: tip({ trigger: "item", formatter: p => {
      const [rec, spend, prob, orders, id, country] = p.value;
      return `<b>Customer #${id}</b> · ${country}<br>${rec} days since last order<br>${orders} orders · ${gbp(spend)} per 90 days<br>Churn chance <b>${pct(prob, 0)}</b>`;
    } }),
    visualMap: { dimension: 2, min: 0, max: 1, orient: "horizontal", left: 0, top: 0, itemWidth: 10, itemHeight: 120,
      text: ["likely to leave", "likely to stay"], textStyle: { color: INK2 }, inRange: { color: RISK }, calculable: false },
    xAxis: axisY({ name: "days since last order", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: INK2 },
      min: 0, max: xMax, splitLine: { show: false }, axisLine: { show: true, lineStyle: { color: INK } } }),
    yAxis: axisY({ type: "log", min: 10, axisLabel: { color: INK2, formatter: short } }),
    series: [{
      type: "scatter", data: pts, symbolSize: v => Math.min(16, 3 + Math.sqrt(v[3]) * 1.6),
      itemStyle: { opacity: 0.85, borderColor: PAPER, borderWidth: 0.6 },
      markArea: { silent: true, itemStyle: { color: "rgba(226,89,31,0.06)" },
        label: { position: "insideTopRight", color: DOWN, fontWeight: 600, fontSize: 12 },
        data: [[{ name: "Valuable and going quiet", coord: [90, medSpend] }, { coord: [xMax, spends[spends.length - 1] * 1.2] }]] },
      markLine: { silent: true, symbol: "none", lineStyle: { color: INK2, type: [4, 4] },
        label: { color: INK2, fontSize: 11 },
        data: [{ xAxis: 90, label: { formatter: "90 days", position: "end" } },
               { yAxis: medSpend, label: { formatter: "typical customer", position: "insideEndTop" } }] },
    }],
  });
}

function cohorts(d) {
  const c = d.cohorts;
  const cells = c.cells.filter(x => x[0] > 0);
  const m1 = cells.filter(x => x[0] === 1).map(x => x[2]);
  const avg1 = m1.reduce((s, v) => s + v, 0) / m1.length;
  $("h-cohort").textContent = `Only about ${pct(avg1, 0)} of new customers order again the following month`;
  const max = Math.max(...cells.map(x => x[2]));
  mount("chart-cohort", {
    grid: { left: 4, right: 10, top: 26, bottom: 30, containLabel: true },
    tooltip: tip({ formatter: p => `<b>Started ${monthName(c.cohorts[p.value[1]])}</b> (${c.sizes[p.value[1]]} customers)<br>${pct(p.value[2], 0)} ordered ${p.value[0] + 1} month${p.value[0] ? "s" : ""} later` }),
    visualMap: { show: false, min: 0, max, inRange: { color: HEAT.slice(1) } },
    xAxis: axisX({ type: "category", data: [...Array(12).keys()].map(i => i + 1), position: "top", axisLine: { show: false },
      name: "months after first order", nameLocation: "middle", nameGap: 22, nameTextStyle: { color: INK2 }, axisLabel: { color: INK2 } }),
    yAxis: axisX({ type: "category", data: c.cohorts.map(m => date(m + "-01", { month: "short", year: "2-digit" })), inverse: true,
      axisLine: { show: false }, axisLabel: { color: INK } }),
    series: [{ type: "heatmap", data: cells.map(x => ({ value: [x[0] - 1, x[1], x[2]],
      label: { color: x[2] / max > 0.5 ? "#fff" : INK } })),
      itemStyle: { borderColor: PAPER, borderWidth: 2 },
      label: { show: true, fontSize: 10, fontFamily: "IBM Plex Mono", formatter: p => Math.round(p.value[2] * 100) } }],
  });
}

function customers(d) {
  const ch = d.churn, best = ch.metrics[0];
  $("n-model").textContent = `Ranked by revenue at risk = chance of no order in 90 days × what they usually spend in 90 days. ` +
    `The ${nice(best.model).toLowerCase()} model was trained on one period and tested on a later one: ROC-AUC ${best.roc_auc.toFixed(2)}, ` +
    `and ${pct(best.precision_top_20pct, 0)} of the customers it ranked in its top fifth did stop ordering (base rate ${pct(best.churn_rate, 0)}).`;
  $("top-customers").innerHTML =
    `<tr><th>Customer</th><th>Country</th><th class="num">Days since order</th><th class="num">Orders</th><th class="num">Churn chance</th><th class="num">At risk, 90 days</th></tr>` +
    ch.top_customers.slice(0, 10).map(c => `<tr><td class="mono">#${c.customer_id}</td><td>${c.country}</td>
      <td class="num">${c.recency_days}</td><td class="num">${c.orders}</td>
      <td class="num">${pct(c.probability, 0)}<span class="meter"><i style="width:${Math.round(c.probability * 100)}%"></i></span></td>
      <td class="num mono">${gbp(c.revenue_at_risk)}</td></tr>`).join("");
}

// ---------- 05 ask ----------
const STOP = new Set("a an the in on of for to and or is was were did do does what why how which who when much many by with about vs versus than me show tell".split(" "));
const tokens = s => s.toLowerCase().replace(/[^a-z0-9 ]/g, " ").split(/\s+/).filter(t => t && !STOP.has(t));

function ask(d) {
  const docs = d.notes.map(n => tokens(n.title + " " + n.text));
  const df = {};
  docs.forEach(ts => new Set(ts).forEach(t => (df[t] = (df[t] || 0) + 1)));
  const idf = t => Math.log((1 + docs.length) / (1 + (df[t] || 0))) + 1;
  const search = q => {
    const qt = tokens(q);
    return d.notes.map((n, i) => {
      const tf = {};
      docs[i].forEach(t => (tf[t] = (tf[t] || 0) + 1));
      return { n, s: qt.reduce((s, t) => s + (tf[t] ? (1 + Math.log(tf[t])) * idf(t) : 0), 0) };
    }).filter(r => r.s > 0).sort((a, b) => b.s - a.s).slice(0, 2);
  };
  const run = q => {
    const hits = search(q);
    $("ask-answer").innerHTML = hits.length
      ? hits.map(h => `<article><h4>${h.n.title}</h4><p>${h.n.text}</p></article>`).join("")
      : "<p>Nothing in the notes matches. Try a month and year, the forecast, or churn.</p>";
  };
  const months = d.notes.filter(n => n.id.startsWith("month-")).map(n => n.title.replace(" revenue", ""));
  const ex = ["What does the next quarter forecast look like?", "Which customers might churn?"];
  if (months.length > 14) ex.push(`Why did revenue change in ${months[13]}?`, `How did ${months[months.length - 3]} go?`);
  $("ask-chips").innerHTML = ex.map(e => `<button type="button">${e}</button>`).join("");
  document.querySelectorAll("#ask-chips button").forEach(b => b.addEventListener("click", () => { $("ask-input").value = b.textContent; run(b.textContent); }));
  $("ask-form").addEventListener("submit", e => { e.preventDefault(); const q = $("ask-input").value.trim(); if (q) run(q); });
}

async function init() {
  const d = await (await fetch("data/dashboard.json", { cache: "no-store" })).json();
  $("demo-banner").hidden = !d.meta.demo;
  $("footer-meta").textContent = `Refreshed ${d.meta.generated_at} from ${d.meta.rows.toLocaleString()} transaction lines. Data: ${d.meta.source}.`;
  masthead(d);
  [fan, bridge, pareto, calendar, hours, riskMap, cohorts, customers, ask].forEach(f => {
    try { f(d); } catch (e) { console.error(f.name, e); }
  });
  let t;
  window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => charts.forEach(c => c.resize()), 120); });
}

init().catch(e => { $("headline").textContent = "Could not load data/dashboard.json"; console.error(e); });
