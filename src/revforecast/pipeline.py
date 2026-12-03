"""Run everything: data -> forecast -> churn -> notes -> exports.

    python -m revforecast.pipeline           # real UCI data (downloads on first run)
    python -m revforecast.pipeline --demo    # small synthetic dataset, no download
"""

from __future__ import annotations

import argparse
import shutil
import time

from . import assistant, churn, config, data, export, forecast


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="use synthetic data instead of downloading")
    ap.add_argument("--refresh", action="store_true", help="re-read the raw Excel file")
    args = ap.parse_args(argv)

    t0 = time.time()
    tx = data.make_demo_transactions() if args.demo else data.load_transactions(refresh=args.refresh)
    print(f"Loaded {len(tx):,} transaction lines, {tx['invoice_date'].min():%Y-%m-%d} "
          f"to {tx['invoice_date'].max():%Y-%m-%d}")

    fc = forecast.run(tx)
    print("\nForecast backtest (lower WAPE is better):")
    print(fc.metrics.round(4).to_string(index=False))

    ch = churn.run(tx)
    print("\nChurn model, out-of-time test:")
    print(ch.metrics.round(4).to_string(index=False))

    notes = assistant.build_notes(tx, fc, ch)
    retrieval = assistant.evaluate_retrieval(notes)
    print(f"\nRetrieval check: {retrieval}")

    export.powerbi_tables(tx, fc, ch, out=config.POWERBI_DIR)
    dash = export.dashboard_json(tx, fc, ch, notes, retrieval, demo=args.demo)
    export.write_json(dash, config.OUTPUT_DIR / "dashboard.json")
    export.write_json(notes, config.OUTPUT_DIR / "notes.json")
    export.write_json(dash["kpis"], config.OUTPUT_DIR / "metrics.json")

    # copy into the website folder
    export.write_json(dash, config.SITE_DATA_DIR / "dashboard.json")
    pbi_site = config.SITE_DATA_DIR / "powerbi"
    shutil.copytree(config.POWERBI_DIR, pbi_site, dirs_exist_ok=True)

    k = dash["kpis"]
    print(f"\nNext 12 weeks forecast: £{k['forecast_next_12w']:,.0f} "
          f"(80% range £{k['forecast_low']:,.0f} to £{k['forecast_high']:,.0f})")
    print(f"Revenue at risk next 90 days: £{k['revenue_at_risk_90d']:,.0f} "
          f"from {k['customers_high_risk']:,} high-risk customers")
    print(f"Done in {time.time() - t0:.0f}s. Outputs in {config.OUTPUT_DIR}")
    return dash


if __name__ == "__main__":
    main()
