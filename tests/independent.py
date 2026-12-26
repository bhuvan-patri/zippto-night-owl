"""Recompute Q1-Q12 with csv and Decimal, independent of the analytical SQL.

Run python tests/independent.py [directory containing the extracted v1.1 CSVs].
Amounts are INR. Ratios stay unrounded until JSON serialization.
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path


def calculate(raw):
    def rows(table):
        with (raw / f"{table}.csv").open(encoding="utf-8-sig", newline="") as f:
            yield from csv.DictReader(f)

    costs = json.loads((raw / "cost_sheet.json").read_text(), parse_float=Decimal)
    ride = {int(r["hour"]): Decimal(r["rider_cost_per_order"]) for r in rows("cost_rider_by_hour")}
    stores = {r["store_id"]: r["city"] for r in rows("stores")}
    enabled = {r["store_id"] for r in rows("stores") if r["night_enabled"] == "True"}
    groups = {r["customer_id"]: r["experiment_group"] for r in rows("experiment_assignment")}
    assigned = Counter(groups.values())
    launch = date(2026, 9, 28)
    days = 8 * 7
    fixed = costs["night_store_cost_per_store_per_night_inr"]

    # Two passes keep the check independent of whether a refund precedes its sale.
    occurrences, refunds, audit = Counter(), {}, Counter()
    for r in rows("orders"):
        key = r["order_id"]
        occurrences[key] += 1
        utc = r["created_at"].endswith("Z")
        assert utc == (r["source_system"] == "legacy_pos")
        audit["utc"] += utc
        audit["city_alias"] += r["city"] != stores[r["store_id"]]
        if r["status"] == "REFUNDED" and occurrences[key] == 1:
            assert key.endswith("-R") and Decimal(r["gmv"]) < 0 and r["is_test"] == "False"
            at = datetime.fromisoformat(r["created_at"].removesuffix("Z"))
            posted = at + timedelta(minutes=330) if utc else at
            refunds[key[:-2]] = (-Decimal(r["gmv"]), posted, r["customer_id"], r["store_id"])
    audit.update(raw=occurrences.total(), unique=len(occurrences), refunds=len(refunds))

    totals, by_city = defaultdict(Counter), defaultdict(Counter)
    users, orders, occupied = Counter(), Counter(), set()
    duplicates = {}
    for r in rows("orders"):
        key, store = r["order_id"], r["store_id"]
        city, stamp = stores[store], r["created_at"]
        wall = datetime.fromisoformat(stamp.removesuffix("Z"))
        local = wall + timedelta(minutes=330) if stamp.endswith("Z") else wall
        if occurrences[key] > 1:
            normalized = dict(r, city=city, created_at=local, source_system="IST")
            if key in duplicates:
                assert duplicates[key] == normalized, "Conflicting event versions"
                continue
            duplicates[key] = normalized
        if r["is_test"] == "True":
            audit["test"] += 1
            continue
        if r["status"] != "DELIVERED":
            assert r["status"] in ("CANCELLED", "REFUNDED")
            audit["cancelled"] += r["status"] == "CANCELLED"
            continue
        audit["delivered"] += 1
        audit["band_switch"] += (wall.hour < 4) != (local.hour < 4)
        audit["launch_switch"] += (wall.date() >= launch) != (local.date() >= launch)
        audit["naive_night"] += wall.date() >= launch and wall.hour < 4
        refund = 0
        if key in refunds:
            refund, posted, buyer, parent_store = refunds.pop(key)
            assert buyer == r["customer_id"] and parent_store == store and posted >= local
            audit["refund_cross_launch"] += local.date() < launch <= posted.date()
            audit["refund_after_window"] += posted.date() >= launch + timedelta(days=days)
            if local.date() >= launch:
                audit["refund_post_sale"] += 1
                audit["refund_band_switch"] += (posted.hour < 4) != (local.hour < 4)
        if local.date() < launch:
            continue
        assert local.date() < launch + timedelta(days=days)
        band = "night" if local.hour < 4 else "day"
        gmv, disc, fee = map(Decimal, (r["gmv"], r["discount"], r["delivery_fee"]))
        revenue = costs["gross_margin_on_goods"] * (gmv - disc) + fee
        variable = revenue - ride[local.hour] - costs["packaging_cost_per_order"]
        on_time = Decimal(r["delivered_minutes"]) <= Decimal(r["promised_minutes"])
        totals[band].update(n=1, gmv=gmv, refund=refund, on_time=int(on_time), margin=variable)
        by_city[city]["net_gmv"] += gmv - refund
        if band == "night":
            assert store in enabled
            occupied.add((store, local.date()))
            by_city[city].update(n=1, margin=variable)
            user = r["customer_id"]
            users[user] += 1
            orders[groups[user]] += 1
    assert not refunds, "Some refunds lack a delivered parent"
    # Charge the whole calendar, bypassing any order-level cost allocation.
    for store in sorted(enabled):
        totals["night"]["margin"] -= days * fixed
        by_city[stores[store]]["margin"] -= days * fixed
    audit.update(store_nights=len(enabled) * days, empty=len(enabled) * days - len(occupied))
    cm = {c: t["margin"] / t["n"] for c, t in by_city.items()}
    net = {c: t["net_gmv"] for c, t in by_city.items()}
    rate = {g: orders[g] / n for g, n in assigned.items()}
    repeats = sum(n >= 2 for n in users.values())
    answers = {
        "Q1": audit["delivered"],
        "Q2": dict(sorted(net.items(), key=lambda kv: -kv[1])),
        "Q3": 100 * totals["night"]["n"] / sum(t["n"] for t in totals.values()),
        "Q4": {k: t["gmv"] / t["n"] for k, t in totals.items()},
        "Q5": {k: 100 * t["on_time"] / t["n"] for k, t in totals.items()},
        "Q6": {k: t["margin"] / t["n"] for k, t in totals.items()},
        "Q7": min(cm, key=cm.get),
        "Q8": 100 * repeats / len(users),
        "Q9": {k: 100 * t["refund"] / t["gmv"] for k, t in totals.items()},
        "Q10": audit["raw"] - audit["unique"],
        "Q11": audit["utc"],
        "Q12": {**rate, "lift_pct": 100 * (rate["free_delivery"] / rate["control"] - 1)},
    }
    return dict(answers=answers, audit=audit, totals=totals, city_night_cm=cm,
                repeats=repeats, buyers=len(users), orders=orders, assigned=assigned)


if __name__ == "__main__":
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("tmp/raw")
    print(json.dumps(calculate(directory), default=float, separators=(",", ":")))
