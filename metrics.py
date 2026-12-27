"""Dashboard metrics. Public inputs are aggregates at store, hour and assignment level."""
from datetime import date, timedelta
import pandas as pd

START = date(2026, 8, 3)
CITIES = ['Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad']
ARMS = {'All':'Both groups', 'control':'Control', 'free_delivery':'Free delivery'}
BANDS = {'Night':'Night', 'Day':'Day', 'All':'All hours'}
PERIODS = {'Post':'Since launch', 'All':'All 16 weeks', 'Pre':'Before launch'}
for i in range(16):
    d = START + timedelta(weeks=i)
    PERIODS[f'W{i+1:02}'] = f'W{i+1:02} · {d:%d %b} – {d+timedelta(days=6):%d %b}'
MEASURES = ['n','gmv','discount','delivery_fee','refund','revenue','rider','pack',
            'variable_cm','store_cost','cm','ontime']


def select(facts, filters):
    rows = facts
    for key in ('band','city','store','arm'):
        if filters[key] != 'All':
            rows = rows.loc[rows[key].eq(filters[key])]
    period = filters['period']
    if period in ('Post','Pre'):
        rows = rows.loc[(rows.week >= 'W09') == (period == 'Post')]
    elif period != 'All':
        rows = rows.loc[rows.week.eq(period)]
    return rows


def customers(repeats, filters):
    part = repeats
    for key, value in filters.items():
        part = part.loc[part[key].eq(value)]
    if part.empty:
        return 0, 0
    return int(part.buyers.iloc[0]), int(part.repeaters.iloc[0])


def group(frame, key):
    part = frame.groupby(key,observed=True)[MEASURES].sum()
    part['Margin/order'] = part.cm / part.n
    part['AOV'] = part.gmv / part.n
    part['On-time %'] = 100 * part.ontime / part.n
    part['Refund %'] = 100 * part.refund / part.gmv
    part['Net GMV'] = part.gmv - part.refund
    return part.rename(columns={'n':'Orders','gmv':'GMV','cm':'Margin'})
