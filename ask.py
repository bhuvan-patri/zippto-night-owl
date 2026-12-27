"""A small, deterministic question interface. No generated SQL or remote calls.

Examples
    Which city has the worst night margin per order?
    Compare day and night AOV in Mumbai
    Night repeat rate by group
    Show W12 on-time % in Bengaluru
    Did free delivery lift orders?
    Did night buyers order more during the day?
    Forecast night orders
    Q6

Only the dimensions mentioned override dashboard filters, for this answer only.
Q numbers, forecasts and statistical tests use their original stated populations.
"""
import json
import re
from pathlib import Path

import pandas as pd
from metrics import customers, select

OUTPUT = Path(__file__).resolve().parent / "output"
HELP = ("Ask for one measure, optionally by city, band, group or week. Try "
        "“Night margin per order by city”, “W12 Mumbai repeat rate”, "
        "“Compare day and night AOV”, “Experiment lift”, “Forecast” or Q1 to Q12.")
CITIES = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
          "mumbai": "Mumbai", "bombay": "Mumbai", "gurugram": "Gurugram",
          "gurgaon": "Gurugram", "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
PERIOD = {"All": "all 16 weeks", "Post": "since launch (W09–W16)", "Pre": "pre-launch (W01–W08)"}
ARM = {"All": "both groups", "free_delivery": "free delivery", "control": "control"}

# Reject unknown words rather than silently dropping qualifiers such as a missing
# city, a calendar month, a product name or an unsupported statistic.
WORDS = set("""
    a an the show give tell me please find get check report list compare rank ranked
    what s are how many much were was is has have did do does had there it us our i
    at in for by from through against and vs versus with of on to as more or
    between both all across each every during also than only any most less per which
    overall total combined full history entire data dataset cleaned cleaning raw rows
    too you least minus including no one count number breakdown why lose size explain
    after before since pre post launch week weeks weekly trend 16
    city cities store stores band bands group groups arm arms control paid free
    delivery treatment fee waiver experiment results result effect impact lift
    conversion frequency assigned significant significance randomization randomisation
    balance srm novelty fade fading increase improve work cause
    day days daytime night nights late order orders delivered deliveries placed
    users user buyer buyers customers customer negative positive worst best lowest
    highest top bottom fewest least money margin margins contribution cm profit
    profitable profitability loss losses losing make making
    value average basket aov gross merchandise net gmv revenue refund refunds refunded
    discount discounts cost costs repeat repeaters rate time ontime within promised
    minutes share percent percentage two twice 2 removed duplicate duplicates
    remove utc timestamps stamped recorded
    forecast forecasts forecasting predict prediction next four 4 help
""".split()) | set(CITIES)


def _load(name):
    return json.loads((OUTPUT / name).read_text(encoding="utf-8"))


def _money(x):
    return f"₹{x:,.2f}" if x >= 0 else f"-₹{-x:,.2f}"


def _answer(number):
    a = _load("answers.json")[f"Q{number}"]
    when = {1: "all 16 weeks", 10: "all raw rows", 11: "all raw rows"}.get(number, "since launch")
    if number == 2:
        result = "Net GMV · " + " · ".join(f"{c} {_money(v)}" for c, v in sorted(a.items(), key=lambda x: -x[1]))
    elif number in (4, 5, 6, 9):
        label = {4: "AOV", 5: "On time", 6: "Margin per order", 9: "Refund rate"}[number]
        values = [_money(a[b]) if number in (4, 6) else f"{a[b]:.2f}%" for b in ("night", "day")]
        result = f"{label} · Night {values[0]} · Day {values[1]}"
    elif number == 12:
        result = (f"Night orders per assigned user · Free {a['free_delivery']:.5f} · "
                  f"Control {a['control']:.5f} · Lift {a['lift_pct']:+.2f}%")
    elif number in (3, 8):
        result = ("Night order share" if number == 3 else "Night repeat rate") + f" {a:.2f}%"
    elif number == 7:
        result = f"Lowest night margin per order · {a}"
    else:
        result = f"{a:,} " + {1: "delivered orders", 10: "duplicate rows removed", 11: "UTC rows"}[number]
    return f"{result}. Q{number} · {when} · all cities and groups, independent of filters."


def _study(q):
    """Return a whole-study estimate only for recognized analysis questions."""
    if re.search(r"\b(forecast\w*|predict\w*|next 4 weeks|next four weeks)\b", q):
        if re.search(r"\b(day|daytime|aov|gmv|repeat|refund|conversion|margin|profit|free|control)\b", q):
            return "The forecast covers night order volume only."
        f = _load("forecast.json")
        first, last = f["forecast"][0], f["forecast"][-1]
        return (f"Forecast of {f['total_orders']:,} night orders from {first['week_start']} to "
                f"{last['week_end']}. Weekly path " + ", ".join(f"{w['orders']:,}" for w in f["forecast"])
                + ". All cities, current footprint and fee mix, independent of filters. "
                "There is only one full four-week historical replay.")
    if "night" in q and "more" in q and re.search(r"\b(day|daytime)\b", q) and re.search(r"\b(buyers|users|customers)\b", q):
        a = _load("experiment.json")["day_association"]
        return (f"Since launch, night buyers placed {a['night_users']:.3f} daytime orders per user "
                f"versus {a['others']:.3f} for everyone else. Difference {a['diff']:+.3f} "
                f"(95% CI {a['lo']:+.3f} to {a['hi']:+.3f}). Observational, all users, independent of filters.")
    waiver = re.search(r"\b(free delivery|waiver)\b", q)
    if not (waiver and re.search(r"\b(work|cause|do to|increase|improve)\b", q)) and not re.search(
        r"\b(lift|conversion|frequency|assigned|novelty|significant|significance|effect|impact|"
        r"fade|fading|experiment(?! groups?| arms?)|randomi[sz]ation|srm)\b", q
    ):
        return None
    exp = _load("experiment.json")
    effects = exp["effects"]
    scope = f" Full trial, {exp['checks']['assigned']:,} assigned users since launch, independent of filters."
    if "work" in q and waiver:
        return (f"Free delivery lifted night orders per assigned user by {effects['frequency']['lift_pct']:.2f}% "
                f"and changed night contribution per assigned user by {_money(effects['policy_cm_user']['diff'])} "
                "at fixed capacity." + scope)
    if re.search(r"randomi[sz]ation|srm|balance", q):
        return (f"50/50 split test p={exp['srm_p']:.3f}. Largest absolute standardized baseline "
                f"difference {exp['checks']['max_abs_smd']:.3f}." + scope)
    if re.search(r"novelty|fade|fading", q):
        change = effects["weekly_change"]
        return (f"Weekly night frequency lift moved from {effects['weekly_first_half']['lift_pct']:+.2f}% "
                f"to {effects['weekly_second_half']['lift_pct']:+.2f}% between four-week halves. "
                f"The change in the absolute gap was {change['diff']:+.4f} orders per user per week "
                f"(95% CI {change['lo']:+.4f} to {change['hi']:+.4f})." + scope)
    metric, unit = "frequency", "Night orders per assigned user"
    if re.search(r"refund|repeat|on time|gmv|delivery time", q):
        return "Try experiment frequency, conversion, AOV, margin or novelty."
    if re.search(r"\b(day|daytime)\b", q):
        if re.search(r"margin|\bcm\b|profit|conversion|aov|value", q):
            return "The daytime test here covers orders per assigned user."
        metric, unit = "day_post", "Day orders per assigned user"
    elif "conversion" in q:
        metric, unit = "conversion_pct", "Night conversion in % (gap in percentage points)"
    elif re.search(r"margin|\bcm\b|profit", q):
        metric, unit = "policy_cm_user", "Night contribution in ₹ per assigned user at fixed capacity"
        if "per order" in q:
            metric, unit = "policy_cm_order", "Night contribution in ₹ per order at fixed capacity"
    elif "aov" in q or "order value" in q:
        metric, unit = "aov", "Night AOV in ₹"
    e = effects[metric]
    lift = f" Lift {e['lift_pct']:+.2f}%." if "lift_pct" in e else ""
    p = f"p={e['p']:.3f}" if e["p"] >= .001 else "p<0.001"
    return (f"{unit} · Free {e['free_delivery']:.4f} · Control {e['control']:.4f}. "
            f"Gap {e['diff']:+.4f} (95% CI {e['lo']:+.4f} to {e['hi']:+.4f}, {p})." + lift + scope)


def _measure(q):
    """Recognize one metric. Ordering prevents 'per order' becoming an order count."""
    if "repeat" in q or "2 or more" in q or "twice" in q:
        return "Repeat buyers" if re.search(r"how many|number of|count", q) else "Repeat rate"
    if "refund" in q and "net gmv" not in q:
        return "Refund rate" if re.search(r"rate|percent|%", q) else "Refunds"
    if re.search(r"on time|ontime|within the promised", q):
        return "On time"
    if "share" in q or re.search(r"(percent|percentage|%) of orders", q):
        return "Night share" if "night" in q else None
    if "aov" in q or "average order value" in q or "average basket" in q:
        return "AOV"
    if re.search(r"margin|\bcm\b|profit|losing|loss|mak\w+ money", q):
        if re.search(r"\b(total|overall|combined|loss|losing)\b", q) and "per" not in q:
            return "Total margin"
        return "Margin per order"
    if "net gmv" in q:
        return "Net GMV"
    if "gmv" in q or "gross merchandise" in q:
        return "GMV"
    if "revenue" in q:
        return "Net revenue"
    if "store cost" in q:
        return "Store cost"
    if re.search(r"\b(customers|buyers|users)\b", q):
        return "Buyers"
    if re.search(r"\borders?\b|deliveries", q):
        return "Delivered orders"
    return None


def _value(metric, rows, filters, repeats):
    n = rows.n.sum()
    if not n:
        return None
    if metric in ("Repeat rate", "Repeat buyers", "Buyers"):
        # Buyers overlap across time and stores. Look up the exact deduplicated
        # cohort for this slice instead of summing local distinct counts.
        buyers, repeaters = customers(repeats, filters)
        if not buyers:
            return None
        if metric == "Buyers":
            return buyers
        if metric == "Repeat buyers":
            return repeaters
        return 100 * repeaters / buyers
    if metric == "Night share":
        return 100 * rows.loc[rows.band == "Night", "n"].sum() / n
    if metric == "Net GMV":
        return rows.gmv.sum() - rows.refund.sum()
    if metric == "Refund rate":
        gmv = rows.gmv.sum()
        return 100 * rows.refund.sum() / gmv if gmv else None
    if metric == "On time":
        return 100 * rows.ontime.sum() / n
    if metric == "AOV":
        return rows.gmv.sum() / n
    if metric == "Margin per order":
        return rows.cm.sum() / n
    field = {"GMV": "gmv", "Total margin": "cm", "Refunds": "refund", "Store cost": "store_cost",
             "Net revenue": "revenue", "Delivered orders": "n"}[metric]
    return rows[field].sum()


def respond(question: str, filters: dict, facts: pd.DataFrame, repeats: pd.DataFrame) -> str:
    """Return plain text from a bounded vocabulary and precomputed aggregates."""
    if not question or len(question) > 300:
        return HELP
    q = re.sub(r"[^\w%]+", " ", question.lower().replace("_", " ")).strip()
    number = re.fullmatch(r"(?:q|question|answer)\s*(1[0-2]|[1-9])", q)
    if number:
        return _answer(int(number[1]))
    q = q.replace("last week", "w16").replace("free of charge", "free delivery")
    terms = re.sub(r"\b(w(?:eek)?\s*\d+|s[a-z]{3}\d{2})\b|%", " ", q)
    if set(terms.split()) - WORDS or re.search(r"\b(per user|per buyer|per customer)\b", q):
        return HELP
    if re.search(r"\b(w(?:eek)?\s*\d+) (to|through) ", q):
        return HELP
    if re.search(r"\b(duplicates?|utc)\b", q):
        return _answer(11 if "utc" in q else 10)
    s = {key: filters.get(key, "All") for key in ("city", "band", "period", "arm", "store")}
    cities = list(dict.fromkeys(CITIES[w] for w in q.split() if w in CITIES))
    weeks = list(dict.fromkeys(int(w) for w in re.findall(r"\bw(?:eek)?\s*(\d+)\b", q)))
    if any(w < 1 or w > 16 for w in weeks):
        return "Choose a week from W01 to W16. Launch was W09."
    stores = re.findall(r"\bs[a-z]{3}\d{2}\b", q)
    study = _study(q)
    if study:
        if cities or weeks or stores or "by city" in q:
            return "Study results are available for the full network only. Remove city, store and week qualifiers."
        return study

    metric = _measure(q)
    explain = bool(re.search(r"\b(why|explain)\b", q))
    if metric is None or (explain and metric not in ("Margin per order", "Total margin")):
        return HELP
    if re.search(r"\b(increase|improve|cause|work|raw|discount|discounts)\b", q):
        return HELP
    if ("%" in q or "percent" in q) and metric not in ("Repeat rate", "On time", "Night share", "Refund rate"):
        return HELP
    grouping = []
    if len(cities) > 1 or re.search(r"\b(by|per|each|every|across|which|what) (the )?(city|cities)\b|"
                                  r"\b(best|worst|top|bottom|rank\w*|highest|lowest)\b.*\bcit(y|ies)\b", q):
        grouping.append("city")
    if (cities or "city" in grouping or "all cities" in q) and not (len(cities) == 1 and s["city"] == cities[0]):
        s.update(city=cities[0] if len(cities) == 1 else "All", store="All")
    if "all stores" in q:
        s["store"] = "All"
    if re.search(r"\b(by|each|every|which|across|compare) stores?\b", q):
        s["store"] = "All"
        grouping.append("store")
    if stores:
        matched = facts.loc[facts.store == stores[0].upper(), "city"]
        if len(stores) > 1 or matched.empty or (cities and matched.iloc[0] not in cities):
            return "Choose one valid store in its own city."
        s.update(store=stores[0].upper(), city=matched.iloc[0])
    night, day = "night" in q, bool(re.search(r"\b(days?|daytime)\b", q))
    if metric == "Night share" or "both bands" in q:
        s["band"] = "All"
    elif (night and day) or "by band" in q or "by time of day" in q:
        s["band"] = "All"
        grouping.append("band")
    elif night or day:
        s["band"] = "Night" if night else "Day"
    free = bool(re.search(r"\b(free|treatment|waiver)\b", q))
    control = bool(re.search(r"\b(control|paid)\b", q))
    if (free and control) or re.search(r"\b(by|each|compare|which) (experiment )?(groups?|arms?)\b", q):
        s["arm"] = "All"
        grouping.append("arm")
    elif free or control:
        s["arm"] = "free_delivery" if free else "control"
    elif "both groups" in q or "all groups" in q:
        s["arm"] = "All"
    if re.search(r"\b(pre|before) launch\b", q):
        s["period"] = "Pre"
    elif re.search(r"\b(post|since|from|after) launch\b", q):
        s["period"] = "Post"
    elif re.search(r"\ball (16 )?weeks\b|full history", q):
        s["period"] = "All"
    if len(weeks) > 1 or re.search(r"\b(weekly|by week|each week|per week|trend)\b", q):
        grouping.append("week")
        if weeks:
            s["period"] = "All"
    elif weeks:
        s["period"] = f"W{weeks[0]:02}"
    if len(grouping) > 1:
        return "Compare one dimension at a time. Try “Night margin by city” or “Day vs night margin in Mumbai”."

    rows = select(facts, s)
    if len(cities) > 1:
        rows = rows.loc[rows.city.isin(cities)]
    period = s["period"]
    if weeks:
        rows = rows.loc[rows.week.isin([f"W{w:02}" for w in weeks])]
    time = " vs ".join(f"W{w:02}" for w in weeks) if len(weeks) > 1 else PERIOD.get(period, period)
    place = " vs ".join(cities) if len(cities) > 1 else s["city"]
    labels = [time, place if place != "All" else "all cities",
              s["band"] if s["band"] != "All" else "both bands", ARM[s["arm"]]]
    if s["store"] != "All":
        labels.append(s["store"])
    scope = " · ".join(labels)
    axis = grouping[0] if grouping else None
    if explain and not axis and rows.n.sum():
        per = rows[["revenue", "rider", "pack", "store_cost", "cm"]].sum() / rows.n.sum()
        return (f"Per delivery, net revenue {_money(per.revenue)} less rider {_money(per.rider)}, "
                f"packaging {_money(per.pack)} and store cost {_money(per.store_cost)} leaves "
                f"{_money(per.cm)} contribution. Scope · {scope}.")
    parts = rows.groupby(axis, observed=True) if axis else [("", rows)]
    results = []
    for label, frame in parts:
        current = s.copy()
        if axis:
            current["period" if axis == "week" else axis] = label
            if axis == "store":
                current["city"] = frame.city.iloc[0]
        value = _value(metric, frame, current, repeats)
        if value is not None:
            results.append((ARM.get(label, label), value))
    if not results:
        return f"No matching deliveries or no valid denominator. {scope}."
    if axis in ("city", "store") or re.search(r"\b(worst|best|top|bottom|highest|lowest)\b", q):
        ascending = bool(re.search(r"\b(lowest|worst|bottom|negative|fewest|least)\b", q))
        if metric == "Refund rate" and re.search(r"\b(worst|best)\b", q):
            ascending = not ascending
        results.sort(key=lambda row: row[1], reverse=not ascending)
    def display(value):
        if metric in ("Night share", "On time", "Repeat rate", "Refund rate"):
            return f"{value:.2f}%"
        return f"{value:,.0f}" if metric in ("Delivered orders", "Buyers", "Repeat buyers") else _money(value)
    output = " · ".join(f"{label} {display(value)}".strip() for label, value in results)
    return f"{metric} · {output}. Scope · {scope}."
