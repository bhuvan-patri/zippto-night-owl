"""Reprice the whole night network using observed behavior in each randomized arm."""

import json
import math
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "tmp" / "raw"
LAUNCH = pd.Timestamp("2026-09-28")
WINDOWS = {"all": (0, 56), "first": (0, 28), "last": (28, 56)}


def interval(cm, variance):
    radius = 1.96 * math.sqrt(variance)
    return [round(cm - radius, 2), round(cm + radius, 2)]


def estimate(users, deliveries, fixed):
    # A zero is an observed outcome for every assigned non-buyer.
    margin = deliveries.groupby("customer_id").variable_cm.sum()
    accounts = users.join(margin, how="left").fillna({"variable_cm": 0})
    assert math.isclose(accounts.variable_cm.sum(), deliveries.variable_cm.sum())
    result = {"orders": len(deliveries), "fixed": fixed, "assigned": len(users)}
    variable = {"actual": float(accounts.variable_cm.sum())}
    for arm, label in [("control", "paid"), ("free_delivery", "free")]:
        totals = accounts.loc[accounts.experiment_group == arm, "variable_cm"]
        result[label + "_assigned"] = len(totals)
        variable[label] = len(users) * float(totals.mean())
        if label == "paid":
            variance = len(users) ** 2 * float(totals.var(ddof=1)) / len(totals)

    for label, value in variable.items():
        result[label + "_cm"] = round(value - fixed, 2)
        result[label + "_stress"] = [round(value * scale - fixed, 2) for scale in (0.9, 1.1)]
        result[label + "_break_even_pct"] = round(100 * fixed / value, 2) if value > 0 else None
    result["paid_ci95"] = interval(variable["paid"] - fixed, variance)
    return result, variable, variance


def main():
    assignments = pd.read_csv(RAW / "experiment_assignment.csv")
    customers = pd.read_csv(RAW / "customers.csv")
    users = assignments.merge(customers, on="customer_id", validate="one_to_one").set_index("customer_id")
    assert len(users) == len(assignments) == len(customers)
    orders = pd.read_parquet(ROOT / "tmp" / "clean.parquet")
    night = orders.loc[(orders.band == "Night") & (orders.ts >= LAUNCH)].copy()
    night["day"] = (night.ts - LAUNCH).dt.days
    assert night.day.between(0, 55).all()
    for key in ("city", "experiment_group"):
        assert night[key].eq(night.customer_id.map(users[key])).all()
    stores = pd.read_csv(RAW / "stores.csv")
    enabled = stores[stores.night_enabled].set_index("store_id").city
    assert night.city.eq(night.store_id.map(enabled)).all()
    costs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    price = costs["night_store_cost_per_store_per_night_inr"]

    report = {"totals": {}, "same_sign": {}, "method": {
        "scope": "Night CM in INR. Observed policy vs everyone paying or everyone waived, same stores.",
        "rollout": "Each city arm mean variable CM per assigned user, zeros included, times city users "
                   "less the full fixed bill. National totals sum cities. Assumes stable mix, "
                   "capacity and no effects on other users when coverage changes.",
        "paid_ci95": "Pointwise normal interval using independent customer totals, fixed bills "
                     "and city populations. City variances add. No allowance for rollout risk.",
        "stress": "90% and 110% of variable contribution, equivalent to scaling orders at fixed unit mix.",
        "break_even_pct": "Share of scenario variable contribution needed to cover fixed cost. "
                          "Above 100% requires growth.",
        "split": "Weeks 1-4 and 5-8 reuse the same assigned users. Sign stability is descriptive only.",
    }}
    for label, (start, end) in WINDOWS.items():
        period = night.loc[night.day.between(start, end - 1)]
        report[label] = {}
        fixed_total = variance = 0.0
        combined = {"actual": 0.0, "paid": 0.0, "free": 0.0}
        for city, people in users.groupby("city"):
            orders = period[period.city == city]
            scheduled = int((enabled == city).sum()) * (end - start)
            fixed = scheduled * price
            # Reconcile allocated charges and the otherwise invisible cost of empty nights.
            empty = scheduled - orders.groupby(["store_id", "day"]).ngroups
            assert math.isclose(orders.store_cost.sum() + empty * price, fixed, abs_tol=0.001)
            row, variable, var = estimate(people, orders, fixed)
            assert math.isclose(orders.cm.sum() - empty * price, row["actual_cm"], abs_tol=0.006)
            report[label][city] = row
            fixed_total += fixed
            variance += var
            for scenario in combined:
                combined[scenario] += variable[scenario]
        assert fixed_total == (end - start) * len(enabled) * price
        totals = {k + "_cm": round(v - fixed_total, 2) for k, v in combined.items()}
        totals.update(fixed=fixed_total, paid_ci95=interval(combined["paid"] - fixed_total, variance))
        report["totals"][label] = totals

    for city in report["all"]:
        report["same_sign"][city] = {}
        for key in ("actual", "paid", "free"):
            all_cm, early, late = [report[w][city][key + "_cm"] for w in WINDOWS]
            assert math.isclose(all_cm, early + late, abs_tol=0.011)
            report["same_sign"][city][key] = early * late > 0
    path = ROOT / "output" / "policy.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(report["totals"]["all"])


if __name__ == "__main__":
    main()
