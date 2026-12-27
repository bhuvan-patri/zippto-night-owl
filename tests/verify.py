"""Run python tests/verify.py after the analysis build. No build outputs are rewritten."""
import json
import math
import re
from collections import Counter
from datetime import date, timedelta
from itertools import product
from pathlib import Path

import duckdb

from independent import calculate


def load(name):
    return json.loads(Path("output", name + ".json").read_text(encoding="utf-8"))


def check(actual, expected, label, tol=1e-7):
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys(), (label, actual.keys(), expected.keys())
        for k in expected:
            check(actual[k], expected[k], f"{label}.{k}", tol)
    elif isinstance(expected, str):
        assert actual == expected, (label, actual, expected)
    else:
        assert math.isclose(actual, expected, abs_tol=tol, rel_tol=0), (label, actual, expected)


def answers(db):
    independent = calculate(Path("tmp/raw"))
    saved = load("answers")
    check(saved, independent["answers"], "independent")
    assert list(saved["Q2"]) == list(independent["answers"]["Q2"])
    queries = re.split(r"-- Q\d+\s*", Path("sql/answers.sql").read_text())[1:]
    assert len(queries) == 12
    for i, sql in enumerate(queries, 1):
        result = db.sql(sql)
        rows = result.fetchall()
        key = f"Q{i}"
        if i == 12:
            answer = dict(zip(result.columns, rows[0]))
        elif i == 2:
            answer = dict(rows)
            assert list(answer) == list(saved[key])
        elif i in (4, 5, 6, 9):
            answer = {band.lower(): value for band, value in rows}
        else:
            answer = rows[0][0]
        check(answer, saved[key], key)
    audit = db.sql(Path("sql/audit.sql").read_text())
    check(dict(zip(audit.columns, audit.fetchone())), load("audit"), "audit")
    print("Q1-Q12 match raw CSV + Decimal, SQL and saved answers. Audit reproduced.")


def dashboard(db):
    # Full atomic grain including drill-downs. Every additive filter is a union
    # of these cells. Tolerate floating point noise well below one paisa.
    db.execute("""
        CREATE VIEW facts AS FROM 'data/facts.parquet';
        CREATE VIEW source AS SELECT *, store_id AS store, experiment_group AS arm,
          printf('W%02d', 1 + (dt - DATE '2026-08-03') // 7) AS week FROM clean;
        CREATE VIEW expected AS
        SELECT city, store, band, arm, week, dt, hr, count(*) AS n, sum(gmv) AS gmv,
          sum(discount) AS discount, sum(delivery_fee) AS delivery_fee, sum(refund) AS refund,
          sum(revenue) AS revenue, sum(rider) AS rider, sum(pack) AS pack,
          sum(variable_cm) AS variable_cm, sum(store_cost) AS store_cost, sum(cm) AS cm,
          sum(on_time::INT) AS ontime FROM source GROUP BY ALL
    """)
    keys = "city,store,band,arm,week,dt,hr"
    columns = db.sql("FROM expected").columns
    assert db.sql("FROM facts").columns == columns
    mismatch = " OR ".join(f"abs(f.{k}-e.{k}) > 1e-7 OR f.{k} IS NULL OR e.{k} IS NULL"
                           for k in columns if k not in keys.split(","))
    n = db.sql("SELECT count(*) FROM facts").fetchone()[0]
    assert n == db.sql("SELECT count(*) FROM expected").fetchone()[0]
    bad = db.sql(f"FROM facts f FULL JOIN expected e USING ({keys}) WHERE {mismatch} LIMIT 1")
    assert not bad.fetchone(), "Dashboard fact mismatch"

    # Recount repeats independently, avoiding any sum of per-week repeat rates.
    # Expand each delivery to its one week, one launch period and full history.
    db.execute("""CREATE TABLE expanded AS SELECT city, store, band, arm, customer_id,
        unnest([week, if(post, 'Post', 'Pre'), 'All']) AS period FROM source""")
    actual = Counter(db.sql("FROM 'data/repeats.parquet'").fetchall())
    expected = Counter()
    for geo, band, arm in product(["city,store", "city,'All'", "'All','All'"],
                                  ["band", "'All'"], ["arm", "'All'"]):
        expected.update(db.sql(f"""
          WITH buyers AS (
            SELECT {geo}, {band}, {arm}, period, customer_id, count(*) AS n
            FROM expanded GROUP BY 1,2,3,4,5,6
          )
          SELECT c,b,p,a,s,count(*),sum((n>=2)::INT)
          FROM buyers t(c,s,b,a,p,customer_id,n) GROUP BY 1,2,3,4,5
        """).fetchall())
    assert actual == expected, ((actual-expected).most_common(1), (expected-actual).most_common(1))
    print(f"Dashboard matched {n:,} fact rows and {len(expected):,} repeat slices.")


def experiment(db):
    report = load("experiment")
    rates = load("answers")["Q12"]
    for key, value in rates.items():
        check(report["effects"]["frequency"][key], value, key)
    rows = db.sql("""
        WITH outcomes AS (
          SELECT a.customer_id, a.experiment_group AS arm, count(l.order_id) AS n,
                 coalesce(sum(l.variable_cm),0) AS margin, sum(l.gmv) AS spend,
                 sum(if(l.dt >= DATE '2026-10-26',1,-1) * (l.order_id IS NOT NULL)::INT)/4 AS shift
          FROM assignment a LEFT JOIN launch l ON l.customer_id=a.customer_id AND l.band='Night'
          GROUP BY 1,2
        )
        SELECT arm, count(*), sum(n), countif(n>0), countif(n>1), sum(spend)/sum(n),
               avg(n), var_samp(n)/count(*), avg(margin), var_samp(margin)/count(*),
               avg(shift), var_samp(shift)/count(*) FROM outcomes GROUP BY 1 ORDER BY arm
    """).fetchall()
    for arm, users, orders, buyers, repeat, aov, *_ in rows:
        x = report["arms"][arm]
        assert [x[k] for k in ("assigned","orders","buyers","repeat_buyers")] == [users,orders,buyers,repeat]
        check(report["effects"]["aov"][arm], aov, "AOV")
        check(report["effects"]["conversion_pct"][arm], 100*buyers/users, "conversion")
    control, free = rows
    for metric, i in [("frequency", 6), ("variable_cm_user", 8), ("weekly_change", 10)]:
        difference = free[i] - control[i]
        radius = 1.95996398454 * math.sqrt(free[i+1] + control[i+1])
        for key, value in [("diff", difference), ("lo", difference-radius), ("hi", difference+radius)]:
            check(report["effects"][metric][key], value, metric)
    print("Assignment denominators, experiment effects and paired weekly contrast reproduced.")


def forecast(db):
    report = load("forecast")
    history = [r[0] for r in db.sql("""SELECT count(*) FROM launch WHERE band='Night'
                                       GROUP BY monday ORDER BY monday""").fetchall()]
    assert history == report["history"]
    errors = [abs(history[i-1] - value) for i in range(4,8) for value in history[i:]]
    scores = report["backtest"]
    check(scores["last_week"]["mae"], sum(errors)/len(errors), "rolling MAE")
    winner = min(scores, key=lambda k: scores[k]["mae"])
    assert report["selected"] == winner
    assert len(report["forecast"]) == 4
    for i, row in enumerate(report["forecast"]):
        assert row["week_start"] == (date(2026,11,23) + timedelta(weeks=i)).isoformat()
        assert row["orders"] == row["models"][winner]
    total = sum(row["orders"] for row in report["forecast"])
    assert total == report["total_orders"]
    recent = db.sql("SELECT avg(variable_cm) FROM launch WHERE band='Night' AND dt>='2026-10-26'").fetchone()[0]
    check(report["economics"]["four_week_cm"], total*recent - load("audit")["fixed"]/2, "forecast CM", .005)
    print("Forecast history, baseline backtest, selection, dates and projected CM matched.")


def policy(db):
    report = load("policy")
    # Scale each arm's aggregate variable contribution by its city's assignment
    # ratio, a second route to the per-user rollout estimates.
    for period, condition in [("all", "true"), ("first", "dt<'2026-10-26'"), ("last", "dt>='2026-10-26'")]:
        rows = db.sql(f"""
            WITH sizes AS (
              SELECT city, count(*) AS n, countif(experiment_group='control') AS paid
              FROM users JOIN assignment USING(customer_id) GROUP BY city
            ), sales AS (
              SELECT city, sum(cm) AS actual, sum(store_cost) AS fixed,
                sum(variable_cm) FILTER(experiment_group='control') AS c,
                sum(variable_cm) FILTER(experiment_group='free_delivery') AS f
              FROM ledger WHERE band='Night' AND {condition} GROUP BY city
            )
            SELECT city, actual, c*n/paid-fixed, f*n/(n-paid)-fixed
            FROM sizes JOIN sales USING(city)
        """).fetchall()
        assert {r[0] for r in rows} == report[period].keys()
        for i, metric in enumerate(["actual_cm", "paid_cm", "free_cm"], 1):
            for row in rows:
                check(report[period][row[0]][metric], row[i], metric, .00501)
            check(report["totals"][period][metric], sum(r[i] for r in rows), metric, .00501)
    print("Observed, paid and waived scenario totals matched by city, half and overall.")


def cost_test(db, sql):
    def reconcile():
        count, bad = db.sql("""WITH charges AS (
             SELECT store_id,dt,sum(store_cost) AS billed,sum(n) AS n
             FROM ledger WHERE band='Night' GROUP BY 1,2)
             SELECT count(*), countif(orders IS DISTINCT FROM n OR abs(billed-nightly)>1e-7
                                      OR billed IS NULL OR nightly IS NULL)
             FROM calendar FULL JOIN charges USING(store_id,dt)""").fetchone()
        assert (count, bad) == (load("audit")["store_nights"], 0), "Store-night cost mismatch"

    reconcile()
    # This mutates only the private DuckDB in-memory copy, after all other tests.
    db.execute("DELETE FROM delivered WHERE band='Night' AND store_id='SBEN00' AND dt='2026-09-28'")
    db.execute(sql[sql.index("CREATE OR REPLACE TABLE calendar AS"):])
    reconcile()
    assert db.sql("""SELECT store_id,dt,sum(n),sum(cm),sum(store_cost) FROM ledger
                     WHERE n=0 GROUP BY 1,2""").fetchall() == [("SBEN00", date(2026,9,28), 0, -2300, 2300)]
    print("All store-nights balanced. Synthetic empty night incurred INR 2,300 with zero orders.")


if __name__ == "__main__":
    sql = re.split(r"(?im)^\s*COPY\b", Path("sql/ledger.sql").read_text(), maxsplit=1)[0]
    with duckdb.connect(":memory:", config={"threads": 3}) as db:
        db.execute(sql)
        answers(db)
        dashboard(db)
        experiment(db)
        forecast(db)
        policy(db)
        cost_test(db, sql)
