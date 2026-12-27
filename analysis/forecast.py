"""Four weeks of delivered night orders, conditional on unchanged service and fees."""

import json
from math import ceil
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
LAUNCH = pd.Timestamp("2026-09-28")
HORIZON = 4


def candidates(history, assignment_ratio):
    """Fit using only the weeks available at the origin. Columns are control, free."""
    control, free = history.T
    demand = control + free
    h = np.arange(1, HORIZON + 1)
    trend = np.polyfit(np.arange(1, len(demand) + 1), demand, 1)

    # What if both arms revert to control frequency as the waiver loses novelty?
    # Use a two-week half-life as a scenario assumption, not a fitted parameter.
    baseline = control.mean() * (1 + assignment_ratio)
    recent_excess = (free[-2:] - assignment_ratio * control[-2:]).mean()
    return {
        "last_week": np.repeat(demand[-1], HORIZON),
        "trailing_three": np.repeat(demand[-3:].mean(), HORIZON),
        "expanding_mean": np.repeat(demand.mean(), HORIZON),
        "linear_trend": np.maximum(0, np.polyval(trend, len(demand) + h)),
        "fading_waiver": baseline + max(0, recent_excess) * 0.5 ** (h / 2),
    }


def backtest(history, ratio, first_origin):
    """Give every available origin/target pair one vote. Errors overlap by design."""
    rows = []
    for origin in range(first_origin, len(history)):
        actual = history[origin : origin + HORIZON].sum(axis=1)
        for name, pred in candidates(history[:origin], ratio).items():
            for lead, y in enumerate(actual, 1):
                rows.append((name, origin, lead, int(y), float(pred[lead - 1] - y)))
    trials = pd.DataFrame(rows, columns=["model", "origin", "lead", "actual", "error"])
    scores = {}
    for name, part in trials.groupby("model"):
        err = part.error
        scores[name] = {
            "mae": round(float(err.abs().mean()), 3),
            "wape_pct": round(float(100 * err.abs().sum() / part.actual.sum()), 3),
            "bias": round(float(err.mean()), 3),
            "mae_by_lead": part.groupby("lead").error.apply(lambda x: x.abs().mean()).round(3).tolist(),
        }
    return dict(sorted(scores.items(), key=lambda item: item[1]["mae"]))


def project(history, ratio, variable_cm, fixed):
    scores = backtest(history, ratio, first_origin=4)
    earlier = backtest(history, ratio, first_origin=3)
    best = next(iter(scores))
    paths = candidates(history, ratio)
    forecast = []
    for i in range(HORIZON):
        start = LAUNCH + pd.Timedelta(weeks=len(history) + i)
        counts = {k: round(float(v[i])) for k, v in paths.items()}
        forecast.append({
            "week_start": start.date().isoformat(),
            "week_end": (start + pd.Timedelta(days=6)).date().isoformat(),
            "orders": counts[best],
            "model_min": min(counts.values()),
            "model_max": max(counts.values()),
            "models": counts,
        })

    # Convert orders into an operating decision with recent mix, holding costs fixed.
    total = sum(row["orders"] for row in forecast)
    totals = {name: sum(row["models"][name] for row in forecast) for name in paths}
    recent = history[-4:].sum()
    replay = candidates(history[:4], ratio)[best].sum()
    return {
        "target": "Delivered night orders, all four cities, existing footprint and fee mix",
        "history": history.sum(axis=1).tolist(),
        "selected": best,
        "forecast": forecast,
        "total_orders": total,
        "model_totals": totals,
        "backtest": scores,
        "backtest_design": "After weeks 4 to 7, score every available lead up to four. "
                           "Ten overlapping pairs, four distinct targets. Bias = forecast minus actual.",
        "pairs_by_lead": [4, 3, 2, 1],
        "four_week_replay": {"forecast": round(float(replay)), "actual": int(recent)},
        "sensitivity_first_origin_3_mae": {k: v["mae"] for k, v in earlier.items()},
        "economics": {
            "variable_cm_per_order": round(variable_cm, 6),
            "weekly_fixed_cost": fixed,
            "break_even_per_week": ceil(fixed / variable_cm) if variable_cm > 0 else None,
            "four_week_cm": round(total * variable_cm - HORIZON * fixed, 2),
            "four_week_cm_by_model": {k: round(v * variable_cm - HORIZON * fixed, 2)
                                      for k, v in totals.items()},
        },
        "limitations": "Retrospective model selection with one full four-week replay. "
                       "The range spans model choices, not a probability interval. "
                       "No holiday adjustment. Assumes weeks 5 to 8 variable contribution per order.",
    }


def main():
    raw = ROOT / "tmp" / "raw"
    df = pd.read_parquet(ROOT / "tmp" / "clean.parquet",
                         columns=["ts", "band", "experiment_group", "variable_cm"])
    night = df.loc[(df.ts >= LAUNCH) & (df.band == "Night")]
    week = (night.ts - LAUNCH).dt.days // 7
    counts = pd.crosstab(week, night.experiment_group)
    assert counts.index.tolist() == list(range(8)) and night.ts.dt.normalize().nunique() == 56
    history = counts[["control", "free_delivery"]].to_numpy(dtype=int)
    assert history.sum() == len(night)
    n = pd.read_csv(raw / "experiment_assignment.csv").experiment_group.value_counts()
    ratio = n["free_delivery"] / n["control"]
    stores = int(pd.read_csv(raw / "stores.csv").night_enabled.sum())
    costs = json.loads((raw / "cost_sheet.json").read_text(encoding="utf-8"))
    fixed = 7 * stores * costs["night_store_cost_per_store_per_night_inr"]
    variable_cm = float(night.loc[week >= 4, "variable_cm"].mean())
    result = project(history, ratio, variable_cm, fixed)
    out = ROOT / "output" / "forecast.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(result["selected"], result["total_orders"], "orders over four weeks")


if __name__ == "__main__":
    main()
