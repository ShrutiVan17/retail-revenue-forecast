from revforecast import assistant, churn, forecast


def test_notes_and_retrieval(tx, monkeypatch):
    monkeypatch.delenv("LLM_API_BASE", raising=False)
    notes = assistant.build_notes(tx, forecast.run(tx, horizon=4), churn.run(tx))
    ids = {n["id"] for n in notes}
    assert {"forecast", "churn", "month-2011-03"} <= ids

    r = assistant.Retriever(notes)
    out = assistant.answer("Why did revenue change in March 2011?", r)
    assert out["sources"][0] == "month-2011-03"
    assert out["mode"] == "retrieval"
    assert assistant.answer("next quarter forecast", r)["sources"][0] == "forecast"

    ev = assistant.evaluate_retrieval(notes)
    assert ev["hit_rate_at_3"] > 0.9
