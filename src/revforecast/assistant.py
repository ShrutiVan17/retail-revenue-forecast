"""Ask questions about the numbers in plain English.

The pipeline writes short "insight notes" (one per month, plus notes on the
forecast and on churn). A question is matched to the closest notes with
TF-IDF retrieval. If an OpenAI-compatible endpoint is configured through
environment variables, an LLM writes the answer from those notes only and
cites them; otherwise the retrieved notes are returned as the answer.

    LLM_API_BASE  e.g. https://api.openai.com/v1 or http://localhost:11434/v1 (Ollama)
    LLM_API_KEY   API key (any string for Ollama)
    LLM_MODEL     e.g. gpt-4o-mini or llama3.1
"""

from __future__ import annotations

import json
import os
import urllib.request

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def _money(x: float) -> str:
    return f"£{x:,.0f}"


def _pct(x: float) -> str:
    return f"{x:+.1%}"


def build_notes(tx: pd.DataFrame, fc=None, churn=None) -> list[dict]:
    sales = tx[~tx["is_return"]].copy()
    sales["month"] = sales["invoice_date"].dt.to_period("M")
    returns = tx[tx["is_return"]].copy()
    returns["month"] = returns["invoice_date"].dt.to_period("M")

    monthly = sales.groupby("month")["revenue"].sum()
    by_country = sales.groupby(["month", "country"])["revenue"].sum()
    by_product = sales.groupby(["month", "description"])["revenue"].sum()
    orders = sales.groupby("month")["invoice"].nunique()
    customers = sales.groupby("month")["customer_id"].nunique()
    ret = returns.groupby("month")["revenue"].sum().abs()

    first, last = tx["invoice_date"].min(), tx["invoice_date"].max()
    notes = []
    for m, rev in monthly.items():
        ts = m.to_timestamp()
        partial = (m == first.to_period("M") and first.day > 1) or (m == last.to_period("M"))
        prev, ly = m - 1, m - 12
        parts = [f"{ts:%B %Y} ({ts:%b %Y}, {m}) product revenue was {_money(rev)} "
                 f"from {orders[m]:,} orders and {customers[m]:,} known customers."]
        if partial:
            parts.append("This month is only partly covered by the data, so it looks lower than a full month.")
        if prev in monthly.index:
            change = rev / monthly[prev] - 1
            word = "up" if change >= 0 else "down"
            parts.append(f"Revenue was {word} {abs(change):.1%} versus {prev.to_timestamp():%B %Y}.")
            cdiff = (by_country.loc[m] - by_country.loc[prev].reindex(by_country.loc[m].index).fillna(0))
            mover = cdiff.abs().idxmax()
            parts.append(f"The biggest country change was {mover} ({_money(cdiff[mover])}).")
            pdiff = (by_product.loc[m] - by_product.loc[prev].reindex(by_product.loc[m].index).fillna(0))
            if len(pdiff):
                pm = pdiff.idxmin() if change < 0 else pdiff.idxmax()
                parts.append(f"The product that moved revenue most in that direction was "
                             f"{pm.title()} ({_money(pdiff[pm])}).")
        if ly in monthly.index:
            parts.append(f"Year over year versus {ly.to_timestamp():%B %Y}: {_pct(rev / monthly[ly] - 1)}.")
        top_c = by_country.loc[m].nlargest(3)
        parts.append("Top countries: " + ", ".join(f"{c} {_money(v)}" for c, v in top_c.items()) + ".")
        top_p = by_product.loc[m].nlargest(3)
        parts.append("Top products: " + ", ".join(f"{p.title()} {_money(v)}" for p, v in top_p.items()) + ".")
        parts.append(f"Returns and cancellations: {_money(ret.get(m, 0.0))}.")
        notes.append({"id": f"month-{m}", "title": f"{ts:%B %Y} revenue", "text": " ".join(parts)})

    if fc is not None:
        f = fc.forecast
        total = f["forecast"].sum()
        last_year = fc.weekly.reindex(f["week"] - pd.Timedelta(weeks=52)).sum()
        best = fc.metrics.iloc[0]
        text = (f"Revenue forecast for the next {len(f)} weeks ({f['week'].min():%d %b %Y} to "
                f"{f['week'].max():%d %b %Y}) is {_money(total)}, with an 80% range of "
                f"{_money(f['lower'].sum())} to {_money(f['upper'].sum())}. "
                f"The chosen model is {fc.best_model.replace('_', ' ')}, which had a backtest WAPE of "
                f"{best['wape']:.1%} across rolling 4-week windows. ")
        if last_year > 0:
            text += f"The same weeks last year brought {_money(last_year)} ({_pct(total / last_year - 1)}). "
        others = ", ".join(f"{r.model.replace('_', ' ')} {r.wape:.1%}" for r in fc.metrics.iloc[1:].itertuples())
        text += f"Other models' WAPE: {others}."
        notes.append({"id": "forecast", "title": "Next quarter revenue forecast", "text": text})

    if churn is not None:
        s = churn.scored
        high = s[s["risk_band"] == "High"]
        best = churn.metrics.iloc[0]
        by_country = s.groupby("country")["revenue_at_risk"].sum().nlargest(3)
        text = (f"Churn risk was scored for {len(s):,} customers active in the last year. "
                f"{len(high):,} are high risk (probability above 70%). Expected revenue at risk over the "
                f"next 90 days is {_money(s['revenue_at_risk'].sum())}, of which high-risk customers carry "
                f"{_money(high['revenue_at_risk'].sum())}. The {best['model'].replace('_', ' ')} model scored "
                f"ROC-AUC {best['roc_auc']:.2f} on a later out-of-time period, against a base churn rate of "
                f"{best['churn_rate']:.0%}. Countries with the most revenue at risk: "
                + ", ".join(f"{c} {_money(v)}" for c, v in by_country.items()) + ". "
                f"Top customers at risk by value: "
                + ", ".join(f"#{int(r.customer_id)} ({_money(r.revenue_at_risk)})" for r in s.head(5).itertuples())
                + ".")
        notes.append({"id": "churn", "title": "Customers at risk of churning", "text": text})
    return notes


class Retriever:
    def __init__(self, notes: list[dict]):
        self.notes = notes
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform([f"{n['title']} {n['text']}" for n in notes])

    def search(self, question: str, k: int = 3) -> list[tuple[dict, float]]:
        sims = cosine_similarity(self.vectorizer.transform([question]), self.matrix).ravel()
        order = np.argsort(-sims)[:k]
        return [(self.notes[i], float(sims[i])) for i in order if sims[i] > 0]


SYSTEM_PROMPT = ("You answer questions about a retailer's sales using only the notes provided. "
                 "Cite note ids in square brackets like [month-2011-03]. If the notes do not "
                 "contain the answer, say so. Keep it to a few sentences.")


def _llm_answer(question: str, hits: list[tuple[dict, float]]) -> str | None:
    base, key, model = (os.getenv("LLM_API_BASE"), os.getenv("LLM_API_KEY"), os.getenv("LLM_MODEL"))
    if not (base and key and model):
        return None
    context = "\n\n".join(f"[{n['id']}] {n['text']}" for n, _ in hits)
    body = json.dumps({
        "model": model,
        "temperature": 0,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": f"Notes:\n{context}\n\nQuestion: {question}"}],
    }).encode()
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)["choices"][0]["message"]["content"].strip()
    except Exception as exc:  # network, auth or format problems fall back to retrieval
        print(f"LLM call failed, returning retrieved notes instead: {exc}")
        return None


def answer(question: str, retriever: Retriever, k: int = 3) -> dict:
    hits = retriever.search(question, k)
    if not hits:
        return {"answer": "I couldn't find anything in the notes about that.", "sources": [], "mode": "none"}
    text = _llm_answer(question, hits)
    mode = "llm"
    if text is None:
        mode = "retrieval"
        text = hits[0][0]["text"]
    return {"answer": text, "sources": [n["id"] for n, _ in hits], "mode": mode}


def evaluate_retrieval(notes: list[dict], k: int = 3) -> dict:
    """Hit rate on questions generated from the month notes, phrased three ways."""
    retriever = Retriever(notes)
    templates = ["What was revenue in {full}?", "How did sales do in {short}?",
                 "Why did revenue change in {full}?"]
    total = hits = 0
    for n in notes:
        if not n["id"].startswith("month-"):
            continue
        ts = pd.Period(n["id"][6:], "M").to_timestamp()
        for t in templates:
            q = t.format(full=f"{ts:%B %Y}", short=f"{ts:%b %Y}")
            found = [h["id"] for h, _ in retriever.search(q, k)]
            hits += n["id"] in found
            total += 1
    return {"questions": total, f"hit_rate_at_{k}": hits / total if total else 0.0}
