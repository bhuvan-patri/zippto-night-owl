"""Free delivery experiment. Run from the project root after building the order ledger.

One row per assigned account is the independent unit. Every difference is waiver
minus control. The primary outcome is delivered night orders per assigned account.
Buyer-only measures describe the mix of orders/customers induced by each policy.
"""
import json
import math
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

RAW = Path("tmp/raw")
LAUNCH = pd.Timestamp("2026-09-28")
WEEKS = 8
Z = 1.959963984540054  # Two-sided pointwise 95% normal intervals
CONTROL, FREE = "control", "free_delivery"


def estimate(y, x):
    """Ratio of totals and estimated sampling variance, clustering by customer.

    If every x is 1, the variance is just the sample variance of y divided by n.
    The residual y - ratio*x retains covariance between spend and order count.
    """
    value = y.sum() / x.sum()
    influence = (y - value * x) / x.mean()
    return float(value), float(influence.var(ddof=1) / len(y))


def compare(control, free, lift=False):
    c, vc = control
    f, vf = free
    diff, se = f - c, math.sqrt(vc + vf)
    # Values below floating-point precision are reported as p < .001.
    result = {CONTROL: c, FREE: f, "diff": diff, "lo": diff - Z*se, "hi": diff + Z*se,
              "p": math.erfc(abs(diff) / (math.sqrt(2)*se))}
    if lift:
        # Work on the log scale to preserve a positive ratio of rates.
        radius = Z * math.sqrt(vc / c**2 + vf / f**2)
        result.update(lift_pct=100*(f/c - 1), lift_lo=100*(f/c * math.exp(-radius) - 1),
                      lift_hi=100*(f/c * math.exp(radius) - 1))
    return result


def contrast(treatment, numerator, denominator=None, lift=False):
    y = np.asarray(numerator, dtype=float)
    x = np.ones_like(y) if denominator is None else np.asarray(denominator, dtype=float)
    return compare(estimate(y[~treatment], x[~treatment]), estimate(y[treatment], x[treatment]), lift)


def adjusted(treatment, baseline, outcome):
    """Sensitivity only. Fit separate regressions at the same baseline mix.

    With covariates centered over all users, each intercept predicts the arm
    mean at that common mix. HC2 errors allow nonconstant residual variance.
    """
    x = pd.DataFrame(baseline).drop(columns="Mumbai").to_numpy(dtype=float)  # reference city
    x = np.column_stack([np.ones(len(x)), (x - x.mean(axis=0)) / x.std(axis=0)])

    def fit(mask):
        design = x[mask]
        y = np.asarray(outcome, dtype=float)[mask]
        inverse = np.linalg.inv(design.T @ design)
        weights = design @ inverse
        beta = weights.T @ y
        residual = y - design @ beta
        leverage = (weights * design).sum(axis=1)
        variance = ((weights[:, 0] * residual)**2 / (1 - leverage)).sum()
        return float(beta[0]), float(variance)

    return compare(fit(~treatment), fit(treatment))


def bootstrap_frequency(treatment, orders):
    """Resample customers within arm, including zeros, using count histograms.

    Multinomial draws are equivalent to drawing individual accounts with
    replacement for this statistic, with very little memory required.
    """
    rng = np.random.default_rng(20260928)
    draws = 10000

    def means(values):
        counts, freq = np.unique(values, return_counts=True)
        samples = rng.multinomial(len(values), freq / len(values), size=draws)
        return (samples * counts).sum(axis=1) / len(values)

    c, f = means(orders[~treatment]), means(orders[treatment])
    return {"draws": draws, "diff_ci": np.quantile(f - c, [.025, .975]).tolist(),
            "lift_ci": np.quantile(100*(f/c - 1), [.025, .975]).tolist()}


def read_users():
    assignments = pd.read_csv(RAW / "experiment_assignment.csv", parse_dates=["assigned_at"])
    customers = pd.read_csv(RAW / "customers.csv", parse_dates=["signup_date"])
    assert set(assignments.customer_id) == set(customers.customer_id)
    users = assignments.merge(customers, on="customer_id", validate="one_to_one")
    assert users.assigned_at.eq(LAUNCH).all() and users.signup_date.le(LAUNCH).all()
    assert users.experiment_group.isin([CONTROL, FREE]).all()
    return users.set_index("customer_id").sort_index()


def summarize(orders, users):
    """Explicit reindex retains assigned users with no delivered orders."""
    totals = orders.groupby("customer_id").agg(orders=("order_id", "size"),
                                               gmv=("gmv", "sum"),
                                               margin=("variable_cm", "sum"))
    return totals.reindex(users.index, fill_value=0)


def main():
    users = read_users()
    treated = users.experiment_group.eq(FREE).to_numpy(dtype=bool)
    orders = duckdb.sql("""
        SELECT customer_id, order_id, experiment_group, ts, band, gmv,
               variable_cm, delivery_fee, cm, store_cost
        FROM 'tmp/clean.parquet'
        ORDER BY customer_id, order_id
    """).df()
    assert orders.order_id.is_unique
    assert orders.experiment_group.eq(orders.customer_id.map(users.experiment_group)).all()
    orders["week"] = (orders.ts - LAUNCH).dt.days // 7 + 1
    assert set(orders.week.unique()) == set(range(1-WEEKS, WEEKS+1))
    night = orders[orders.band == "Night"]
    assert night.week.min() == 1 and night.week.max() == WEEKS
    day = orders[orders.band == "Day"]
    pre = summarize(day[day.week <= 0], users)
    post = summarize(day[day.week > 0], users)
    n = summarize(night, users)
    buyer = n.orders > 0
    repeat = n.orders >= 2

    arms = {}
    for arm, mask in [(CONTROL, ~treated), (FREE, treated)]:
        deliveries = night.loc[night.experiment_group == arm]
        fees = deliveries.delivery_fee
        arms[arm] = {
            "assigned": int(mask.sum()), "buyers": int(buyer[mask].sum()),
            "orders": int(n.orders[mask].sum()), "repeat_buyers": int(repeat[mask].sum()),
            "average_fee": float(fees.mean()), "zero_fee_orders": int(fees.eq(0).sum()),
            "allocated_cm_order": float(deliveries.cm.mean()),
            "allocated_store_cost": float(deliveries.store_cost.sum()),
        }
    assert sum(a["orders"] for a in arms.values()) == len(night)
    # Pearson's 50:50 sample-ratio test with one degree of freedom.
    srm_z = (arms[FREE]["assigned"] - arms[CONTROL]["assigned"]) / math.sqrt(len(users))
    balance = {}
    baseline = {"tenure_days": (LAUNCH - users.signup_date).dt.days, "pre_day_orders": pre.orders,
                "pre_day_gmv": pre.gmv, "pre_active": pre.orders > 0,
                **{city: users.city == city for city in sorted(users.city.unique())}}
    for label, values in baseline.items():
        x = np.asarray(values, dtype=float)
        pooled_sd = math.sqrt((x[treated].var(ddof=1) + x[~treated].var(ddof=1)) / 2)
        stats = contrast(treated, x)
        balance[label] = {**stats, "smd": stats["diff"] / pooled_sd}

    # Opening the same network under both fee policies costs the same amount.
    # Dividing that bill by *all* eligible accounts charges empty nights too.
    # This estimates a full-rollout scenario, not an observed store allocation.
    enabled = pd.read_csv(RAW / "stores.csv").night_enabled.sum()
    costs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    bill = float(enabled * 7 * WEEKS * costs["night_store_cost_per_store_per_night_inr"])
    policy_margin = n.margin - bill / len(users)
    assert math.isclose(policy_margin.sum(), night.variable_cm.sum() - bill, abs_tol=.001)
    # No arm owns the cost of an empty store-night. Reconcile it separately.
    unallocated = round(bill - night.store_cost.sum(), 2)
    observed = sum(arm["allocated_cm_order"] * arm["orders"] for arm in arms.values())
    assert math.isclose(observed - unallocated, policy_margin.sum(), abs_tol=.001)

    def effect(y, x=None, lift=False):
        return contrast(treated, y, x, lift)

    effects = {
        "conversion_pct": effect(100*buyer),
        "frequency": effect(n.orders, lift=True),
        "aov": effect(n.gmv, n.orders),
        "variable_cm_user": effect(n.margin),
        "variable_cm_order": effect(n.margin, n.orders),
        "policy_cm_user": effect(policy_margin),
        "policy_cm_order": effect(policy_margin, n.orders),
        "orders_per_buyer": effect(n.orders, buyer),
        "repeat_pct": effect(100*repeat, buyer),
        "repeat_itt_pct": effect(100*repeat),
        "day_pre": effect(pre.orders),
        "day_post": effect(post.orders),
        "day_change": effect(post.orders - pre.orders),
        "day_cm_user": effect(post.margin),
        "total_cm_user": effect(post.margin + policy_margin),
    }

    # A direct treatment-by-period contrast retains within-user covariance.
    # Splitting into equal halves keeps all eight weeks and avoids choosing a
    # breakpoint based on which individual week happens to be significant.
    panel = (night.groupby(["customer_id", "week"]).size().unstack(fill_value=0)
             .reindex(index=users.index, columns=range(1, WEEKS+1), fill_value=0))
    assert np.array_equal(panel.sum(axis=1), n.orders)
    weekly = [{"week": w, **effect(panel[w], lift=True)} for w in panel.columns]
    early = panel.iloc[:, :WEEKS//2].mean(axis=1)
    late = panel.iloc[:, WEEKS//2:].mean(axis=1)
    effects.update(weekly_first_half=effect(early, lift=True), weekly_second_half=effect(late, lift=True),
                   weekly_change=effect(late - early))

    # Descriptive only. Ever buying at night is a post-assignment selection.
    segments = {}
    for label, mask in [("night_users", buyer), ("others", ~buyer)]:
        segments[label] = {"users": int(mask.sum()), "pre": float(pre.orders[mask].mean()),
                           "post": float(post.orders[mask].mean()),
                           "change": float((post.orders[mask] - pre.orders[mask]).mean())}

    checks = {"frequency_bootstrap": bootstrap_frequency(treated, n.orders.to_numpy()),
              "full_bill": bill, "bill_per_assigned": bill / len(users),
              "empty_store_cost": unallocated,
              "max_abs_smd": max(abs(s["smd"]) for s in balance.values()),
              "assigned": len(users), "assignment_date": str(LAUNCH.date()),
              "adjusted": {k: adjusted(treated, baseline, y) for k, y in {
                  "frequency": n.orders, "conversion_pct": 100*buyer,
                  "variable_cm_user": n.margin, "day_post": post.orders,
                  "total_cm_user": post.margin + policy_margin}.items()}}
    results = {"arms": arms, "srm_p": math.erfc(abs(srm_z) / math.sqrt(2)),
               "balance": balance, "effects": effects, "weekly": weekly,
               "day_by_night_use": segments, "checks": checks,
               "day_association": contrast(buyer.to_numpy(), post.orders)}
    # The observational comparison has no treatment or control.
    summary = results["day_association"]
    summary["night_users"] = summary.pop(FREE)
    summary["others"] = summary.pop(CONTROL)
    path = Path("output/experiment.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{path}: {len(users):,} assignments, {len(night):,} delivered night orders")


if __name__ == "__main__":
    main()
