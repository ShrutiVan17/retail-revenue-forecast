"""Portrait 1080x1350 slides for a LinkedIn carousel, drawn from outputs/dashboard.json.

    python -m revforecast.slides      # writes outputs/linkedin/*.png and carousel.pdf
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, LogNorm  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from PIL import Image  # noqa: E402

from . import config  # noqa: E402

PAPER, INK, INK2, RULE = "#f6f3ee", "#1d1b18", "#5f5a52", "#d9d3c8"
BLUE, BLUE_L, BLUE_LL, ACCENT, GREY = "#1757ac", "#84b9f3", "#cce3fd", "#e2591f", "#b9b2a6"
HEAT = LinearSegmentedColormap.from_list("heat", ["#ebe5da", "#b6d5f8", "#519ced", "#1b64be", "#0e3d7e"])
RISK = LinearSegmentedColormap.from_list("risk", ["#efe3d3", "#f2a46f", "#e2591f", "#8f2a12"])
SERIF, SANS = "DejaVu Serif", "DejaVu Sans"
W, H, DPI = 7.2, 9.0, 150  # 1080 x 1350 px

plt.rcParams.update({
    "font.family": SANS, "font.size": 11, "text.color": INK, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.edgecolor": INK, "axes.facecolor": PAPER,
    "figure.facecolor": PAPER, "savefig.facecolor": PAPER, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titlepad": 10,
})


def money(v: float) -> str:
    a, s = abs(v), "-" if v < 0 else ""
    if a >= 1e6:
        return f"{s}£{a / 1e6:.2f}M"
    if a >= 1e3:
        return f"{s}£{a / 1e3:.0f}K"
    return f"{s}£{a:.0f}"


def pct(v: float, d: int = 0) -> str:
    return f"{v * 100:.{d}f}%"


class Deck:
    def __init__(self, total: int):
        self.total, self.n, self.paths = total, 0, []

    def slide(self, kicker: str, headline: str, sub: str | None = None):
        self.n += 1
        fig = plt.figure(figsize=(W, H), dpi=DPI)
        fig.text(0.07, 0.955, f"{self.n:02d} / {self.total:02d}", fontsize=10, color=ACCENT, family="DejaVu Sans Mono")
        fig.text(0.93, 0.955, kicker.upper(), fontsize=9.5, color=INK2, ha="right")
        fig.add_artist(plt.Line2D([0.07, 0.93], [0.945, 0.945], color=INK, lw=1))
        fig.text(0.07, 0.915, headline, fontsize=25, family=SERIF, weight="bold", va="top", linespacing=1.15, wrap=True)
        if sub:
            fig.text(0.07, 0.765, sub, fontsize=12, color=INK2, va="top")
        fig.add_artist(plt.Line2D([0.07, 0.93], [0.05, 0.05], color=RULE, lw=1))
        fig.text(0.07, 0.028, "Shruti Vanparia", fontsize=9.5, weight="bold")
        fig.text(0.93, 0.028, "github.com/ShrutiVan17/retail-revenue-forecast", fontsize=9, color=INK2, ha="right")
        return fig

    def save(self, fig, out: Path, name: str):
        p = out / f"{self.n:02d}_{name}.png"
        fig.savefig(p, dpi=DPI)
        plt.close(fig)
        self.paths.append(p)


def _ax(fig, rect=(0.11, 0.1, 0.82, 0.6)):
    ax = fig.add_axes(rect)
    ax.grid(axis="y", color=RULE, lw=0.8, ls=(0, (2, 3)))
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    return ax


def cover(deck, d, out):
    k = d["kpis"]
    fig = deck.slide("Portfolio project", "I built a revenue\nforecast on 1 million\nreal retail orders")
    stats = [(money(k["forecast_next_12w"]), "revenue forecast,\nnext 12 weeks"),
             (pct(k["forecast_wape"], 1), "forecast error on\nweeks it never saw"),
             (f"{k['customers_high_risk']:,}", "customers likely\nto stop buying"),
             (money(k["revenue_at_risk_90d"]), "revenue at risk,\nnext 90 days")]
    for i, (big, small) in enumerate(stats):
        x, y = 0.07 + (i % 2) * 0.45, 0.56 - (i // 2) * 0.16
        fig.text(x, y, big, fontsize=34, family="DejaVu Sans Mono", color=BLUE if i < 2 else ACCENT, weight="bold")
        fig.text(x, y - 0.055, small, fontsize=11.5, color=INK2, va="top")
    w = d["weekly"]
    ax = fig.add_axes((0.07, 0.1, 0.86, 0.14))
    n = len(w["actual"])
    ax.plot(range(n), w["actual"], color=INK, lw=1.4)
    xf = range(n - 1, n + len(w["forecast"]))
    ax.fill_between(range(n, n + len(w["forecast"])), w["lower"], w["upper"], color=BLUE_LL, lw=0)
    ax.plot(xf, [w["actual"][-1]] + w["forecast"], color=BLUE, lw=1.8, ls=(0, (4, 3)))
    ax.axis("off")
    fig.text(0.07, 0.085, "Swipe to see how  →", fontsize=11, color=ACCENT, weight="bold")
    deck.save(fig, out, "cover")


def forecast(deck, d, out):
    w, k = d["weekly"], d["kpis"]
    fig = deck.slide("The forecast", f"Next 12 weeks:\n{money(k['forecast_next_12w'])}",
                     f"8 in 10 outcomes fall between {money(k['forecast_low'])} and {money(k['forecast_high'])}")
    ax = _ax(fig, (0.12, 0.12, 0.8, 0.56))
    hist = 52
    a = np.array(w["actual"][-hist:], float)
    xa = np.arange(len(a))
    xf = np.arange(len(a) - 1, len(a) + len(w["forecast"]))
    def pin(arr):
        return np.r_[a[-1], arr]
    ax.fill_between(xf, pin(w["lower"]), pin(w["upper"]), color=BLUE_LL, lw=0, label="8 in 10 outcomes")
    ax.fill_between(xf, pin(w["lower_50"]), pin(w["upper_50"]), color=BLUE_L, lw=0, label="half of outcomes")
    ax.plot(xa, a, color=INK, lw=1.8, label="actual")
    ax.plot(xf, pin(w["forecast"]), color=BLUE, lw=2.2, ls=(0, (5, 3)), label="forecast")
    ax.axvline(len(a) - 1, color=INK2, lw=1, ls=(0, (3, 3)))
    ax.text(len(a) - 0.5, ax.get_ylim()[1] * 0.97, "forecast →", fontsize=10, color=INK2, va="top")
    labels = w["weeks"][-hist:] + w["fc_weeks"]
    ticks = list(range(0, len(labels), 8))
    ax.set_xticks(ticks, [date.fromisoformat(labels[i]).strftime("%b %y") for i in ticks])
    ax.yaxis.set_major_formatter(lambda v, _: money(v))
    ax.legend(loc="upper left", frameon=False, fontsize=10, ncol=2)
    deck.save(fig, out, "forecast")


def models(deck, d, out):
    ms = d["backtest"]["models"][::-1]
    best = d["kpis"]["forecast_model"]
    fig = deck.slide("Model test", "The simple model\nbeat the fancy one",
                     "Error on 8 rounds of 4 weeks the models never saw. Lower is better.")
    ax = fig.add_axes((0.32, 0.2, 0.58, 0.45))
    for i, m in enumerate(ms):
        c = BLUE if m["model"] == best else GREY
        ax.hlines(i, 0, m["wape"], color=c, lw=3)
        ax.scatter(m["wape"], i, s=260, color=c, zorder=3)
        ax.text(m["wape"] + 0.012, i, pct(m["wape"], 1), va="center", fontsize=15,
                family="DejaVu Sans Mono", weight="bold" if m["model"] == best else "normal")
    names = {"ridge": "Ridge regression", "seasonal_naive": "Same week\nlast year",
             "moving_average_4w": "4-week average", "gradient_boosting": "Gradient\nboosting"}
    ax.set_yticks(range(len(ms)), [names.get(m["model"], m["model"]) for m in ms], fontsize=13, color=INK)
    ax.set_xlim(0, max(m["wape"] for m in ms) * 1.35)
    ax.xaxis.set_major_formatter(lambda v, _: pct(v))
    ax.spines["left"].set_visible(False)
    ax.tick_params(length=0)
    deck.save(fig, out, "models")


def bridge(deck, d, out):
    b = d["bridge"]
    change = b["end"] - b["start"]
    top = b["steps"][0]
    fig = deck.slide("Revenue bridge", f"Revenue grew {money(change)}.\n{top['label']} added the most." if change >= 0
                     else f"Revenue fell {money(-change)}.", "Last 12 months vs the 12 before, by country")
    ax = _ax(fig, (0.13, 0.14, 0.8, 0.55))
    labels = ["Before"] + [s["label"].replace(" ", "\n", 1) for s in b["steps"]] + ["Now"]
    run, lo = b["start"], [b["start"], b["end"]]
    bottoms, heights, colors = [0], [b["start"]], [INK]
    for s in b["steps"]:
        v = s["value"]
        bottoms.append(run if v >= 0 else run + v)
        heights.append(abs(v))
        colors.append(BLUE if v >= 0 else ACCENT)
        run += v
        lo.append(run)
    bottoms.append(0); heights.append(b["end"]); colors.append(INK)
    floor = np.floor(min(lo) * 0.9 / 1e5) * 1e5
    x = np.arange(len(labels))
    bt = [max(bm, floor) for bm in bottoms]
    hs = [h - (floor - bm if bm < floor else 0) for h, bm in zip(heights, bottoms)]
    ax.bar(x, hs, bottom=bt, color=colors, width=0.62)
    for i, (bm, h) in enumerate(zip(bottoms, heights)):
        if i in (0, len(labels) - 1):
            txt = money(h)
        else:
            v = b["steps"][i - 1]["value"]
            txt = ("+" if v >= 0 else "") + money(v)
        ax.text(i, bm + h + (max(heights[1:-1]) * 0.08), txt, ha="center", fontsize=10.5, family="DejaVu Sans Mono")
    ax.set_ylim(floor, max(b["start"], b["end"], max(lo)) * 1.04)
    ax.set_xticks(x, labels, fontsize=9.5, color=INK)
    ax.yaxis.set_major_formatter(lambda v, _: money(v))
    deck.save(fig, out, "bridge")


def pareto(deck, d, out):
    p = d["pareto"]
    x, y = np.array(p["x"]), np.array(p["y"])
    xa = x[np.argmax(y >= 0.8)]
    xb = x[np.argmax(y >= 0.95)]
    fig = deck.slide("Products", f"{pct(xa)} of products\nbring in 80% of revenue",
                     f"{p['n_products']:,} products, best sellers first")
    ax = _ax(fig, (0.13, 0.12, 0.8, 0.56))
    ax.axvspan(0, xa, color=BLUE_LL, lw=0)
    ax.axvspan(xa, xb, color="#e6eef9", lw=0)
    for lab, cx in (("A", xa / 2), ("B", (xa + xb) / 2), ("C", (xb + 1) / 2)):
        ax.text(cx, 1.03, lab, ha="center", fontsize=22, family=SERIF, weight="bold")
    ax.plot(x, y, color=INK, lw=2.4)
    ax.scatter([xa], [0.8], s=90, color=ACCENT, zorder=3)
    ax.annotate(f"{p['abc_counts']['A']:,} products\n= 80% of revenue", (xa, 0.8), (xa + 0.12, 0.55),
                fontsize=12, weight="bold", arrowprops=dict(arrowstyle="-", color=INK2))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1.1)
    ax.xaxis.set_major_formatter(lambda v, _: pct(v)); ax.yaxis.set_major_formatter(lambda v, _: pct(v))
    ax.set_xlabel("share of products"); ax.set_ylabel("share of revenue")
    deck.save(fig, out, "pareto")


def calendar(deck, d, out):
    data = {date.fromisoformat(dt): v for dt, v in d["calendar"]}
    first, last = min(data), max(data)
    monthly = {}
    for dt, v in data.items():
        monthly[(dt.year, dt.month)] = monthly.get((dt.year, dt.month), 0) + v
    peak = max((k for k in monthly if k != (last.year, last.month)), key=monthly.get)
    fig = deck.slide("Seasonality", f"Every day for two years.\n{date(2000, peak[1], 1):%B} is the peak.",
                     "Darker = more revenue that day. Blank = shop closed.")
    vmax = np.quantile(list(data.values()), 0.97)
    years = [(first, date(first.year + 1, 11, 30)), (date(first.year + 1, 12, 1), last)]
    for r, (a, b) in enumerate(years):
        ax = fig.add_axes((0.1, 0.44 - r * 0.29, 0.84, 0.22))
        start = a - timedelta(days=a.weekday())
        cur = a
        while cur <= b:
            col = (cur - start).days // 7
            row = cur.weekday()
            v = data.get(cur)
            color = HEAT(min(v / vmax, 1)) if v else "#e4ded3"
            ax.add_patch(plt.Rectangle((col, 6 - row), 0.88, 0.88, color=color, lw=0))
            if cur.day == 1:
                ax.text(col, 7.3, cur.strftime("%b"), fontsize=8.5, color=INK2)
            cur += timedelta(days=1)
        ax.set_xlim(-0.5, (b - start).days // 7 + 1.5); ax.set_ylim(-0.3, 8.2)
        ax.set_yticks([6.44, 4.44, 2.44, 0.44], ["Mon", "Wed", "Fri", "Sun"], fontsize=8)
        ax.set_xticks([])
        for s in ax.spines.values():
            s.set_visible(False)
        ax.set_title(f"{a:%b %Y} – {b:%b %Y}", loc="left", fontsize=11, family=SERIF, weight="bold")
    deck.save(fig, out, "calendar")


def hours(deck, d, out):
    hrs = d["hours"]
    m = np.zeros((7, len(hrs)))
    for h, wd, n in d["weekday_hour"]:
        m[wd, hrs.index(h)] = n
    wd, hi = np.unravel_index(m.argmax(), m.shape)
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    fig = deck.slide("Order timing", f"Busiest moment:\n{['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][wd]} at {hrs[hi]}:00",
                     "Orders by day and hour, two years")
    ax = fig.add_axes((0.12, 0.17, 0.82, 0.5))
    ax.imshow(m, cmap=HEAT, aspect="auto")
    for i in range(7):
        for j in range(len(hrs)):
            if m[i, j] > 0 and m[i, j] / m.max() > 0.15:
                ax.text(j, i, f"{int(m[i, j])}", ha="center", va="center", fontsize=7.5,
                        color="white" if m[i, j] / m.max() > 0.55 else INK)
    ax.set_yticks(range(7), days, color=INK)
    ax.set_xticks(range(0, len(hrs), 2), [f"{h}:00" for h in hrs[::2]])
    ax.add_patch(plt.Rectangle((hi - 0.5, wd - 0.5), 1, 1, fill=False, ec=ACCENT, lw=2.5))
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    deck.save(fig, out, "hours")


def cohorts(deck, d, out):
    c = d["cohorts"]
    rows, cols = len(c["cohorts"]), 12
    m = np.full((rows, cols), np.nan)
    for k, i, v in c["cells"]:
        if 1 <= k <= cols:
            m[i, k - 1] = v
    avg1 = np.nanmean(m[:, 0])
    fig = deck.slide("Retention", f"Only {round(avg1 * 100)} in 100 new customers\norder again the next month",
                     "% of each starting month still ordering N months later")
    ax = fig.add_axes((0.15, 0.1, 0.79, 0.6))
    ax.imshow(m, cmap=HEAT, aspect="auto", vmin=0, vmax=np.nanmax(m))
    for i in range(rows):
        for j in range(cols):
            if not np.isnan(m[i, j]):
                ax.text(j, i, f"{m[i, j] * 100:.0f}", ha="center", va="center", fontsize=8.5,
                        color="white" if m[i, j] / np.nanmax(m) > 0.5 else INK)
    labels = [date.fromisoformat(x + "-01").strftime("%b %y") for x in c["cohorts"]]
    ax.set_yticks(range(rows), labels, color=INK, fontsize=9)
    ax.set_xticks(range(cols), [str(i + 1) for i in range(cols)], fontsize=9)
    ax.xaxis.tick_top(); ax.set_xlabel("months after first order"); ax.xaxis.set_label_position("top")
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    deck.save(fig, out, "cohorts")


def risk(deck, d, out):
    k = d["kpis"]
    pts = np.array([[r[0], r[1], r[2], r[3]] for r in d["risk_map"] if r[1] > 0], float)
    fig = deck.slide("Churn risk", f"{k['customers_high_risk']:,} customers worth\n{money(k['revenue_at_risk_90d'])} are drifting away",
                     "Each dot is a customer. Darker = more likely to stop buying.")
    ax = fig.add_axes((0.14, 0.12, 0.8, 0.56))
    order = np.argsort(pts[:, 2])
    p = pts[order]
    ax.scatter(p[:, 0], p[:, 1], c=p[:, 2], cmap=RISK, vmin=0, vmax=1, s=np.clip(6 + np.sqrt(p[:, 3]) * 9, 6, 120),
               alpha=0.85, edgecolors=PAPER, linewidths=0.4)
    ax.set_yscale("log")
    med = np.median(pts[:, 1])
    xmax = pts[:, 0].max() * 1.03
    ax.add_patch(plt.Rectangle((90, med), xmax - 90, pts[:, 1].max() * 2 - med, color=ACCENT, alpha=0.07, lw=0))
    ax.text(xmax * 0.98, pts[:, 1].max() * 1.3, "valuable and\ngoing quiet", ha="right", va="top", color=ACCENT,
            fontsize=12, weight="bold")
    ax.axvline(90, color=INK2, lw=1, ls=(0, (3, 3)))
    ax.set_xlim(0, xmax)
    ax.set_xlabel("days since last order"); ax.set_ylabel("usual spend per 90 days")
    ax.yaxis.set_major_formatter(lambda v, _: money(v))
    ax.grid(False)
    deck.save(fig, out, "risk")


def pipeline(deck, d, out):
    fig = deck.slide("How it works", "It runs itself\non every push", "GitHub Actions: download, clean, train, test, publish")
    steps = [("1M orders", "UCI Online Retail II"), ("Clean", "drop cancelled orders"),
             ("Forecast", "4 models, 8 backtests"), ("Churn model", "tested on a later period"),
             ("Monthly notes", "search + LLM API"), ("Live dashboard", "+ Power BI tables")]
    y = 0.68
    for i, (title, sub) in enumerate(steps):
        box = FancyBboxPatch((0.14, y - 0.075), 0.72, 0.075, boxstyle="square,pad=0", transform=fig.transFigure,
                             fc=BLUE if i == len(steps) - 1 else PAPER, ec=INK, lw=1.4)
        fig.add_artist(box)
        col = "white" if i == len(steps) - 1 else INK
        fig.text(0.18, y - 0.032, title, fontsize=16, family=SERIF, weight="bold", color=col, va="center")
        fig.text(0.82, y - 0.032, sub, fontsize=10.5, color="#dfe9f7" if i == len(steps) - 1 else INK2,
                 ha="right", va="center")
        if i < len(steps) - 1:
            fig.add_artist(plt.Line2D([0.5, 0.5], [y - 0.075, y - 0.098], color=ACCENT, lw=2, transform=fig.transFigure))
        y -= 0.098
    deck.save(fig, out, "pipeline")


def closing(deck, d, out):
    fig = deck.slide("See it live", "Try the dashboard\nyourself")
    fig.text(0.07, 0.62, "shrutivan17.github.io/\nretail-revenue-forecast", fontsize=22, family="DejaVu Sans Mono",
             color=BLUE, weight="bold", va="top", linespacing=1.3)
    fig.text(0.07, 0.45, "Python · scikit-learn · FastAPI\nECharts · Power BI · GitHub Actions", fontsize=14,
             color=INK2, va="top", linespacing=1.6)
    fig.add_artist(plt.Line2D([0.07, 0.93], [0.3, 0.3], color=INK, lw=1))
    fig.text(0.07, 0.25, "Open to AI/ML Engineer\nand Data Analyst roles", fontsize=20, family=SERIF, weight="bold",
             va="top", linespacing=1.2)
    fig.text(0.07, 0.13, "Happy to walk you through it.", fontsize=13, color=ACCENT, weight="bold")
    deck.save(fig, out, "closing")


def main(src: Path = config.OUTPUT_DIR / "dashboard.json", out: Path = config.OUTPUT_DIR / "linkedin") -> list[Path]:
    d = json.loads(Path(src).read_text())
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    makers = [cover, forecast, models, bridge, pareto, calendar, hours, cohorts, risk, pipeline, closing]
    deck = Deck(len(makers))
    for make in makers:
        make(deck, d, out)
    imgs = [Image.open(p).convert("RGB") for p in deck.paths]
    imgs[0].save(out / "carousel.pdf", save_all=True, append_images=imgs[1:], resolution=DPI)
    print(f"Wrote {len(deck.paths)} slides and carousel.pdf to {out}")
    return deck.paths


if __name__ == "__main__":
    main()
