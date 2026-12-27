"""Rebuild DuckDB answers and public aggregates from the untouched v1.1 ZIP."""
from pathlib import Path
import hashlib
import json
import re
import sys
import zipfile
import duckdb

ZIP_SHA = '51695f151f550dbf3268389acac242c2fae7973002977125c353b34df342946e'
TABLES = ['orders','customers','riders','stores','experiment_assignment','cost_rider_by_hour']


def save(name, data):
    Path('output', name + '.json').write_text(
        json.dumps(data, indent=2, default=float, ensure_ascii=False) + '\n', encoding='utf-8')


def queries():
    return re.split(r'-- Q\d+\s*', Path('sql/answers.sql').read_text())[1:]


def build(archive=None):
    for folder in ('tmp/raw','output','data'):
        Path(folder).mkdir(exist_ok=True, parents=True)
    if archive:
        if hashlib.sha256(Path(archive).read_bytes()).hexdigest() != ZIP_SHA:
            raise ValueError('Expected the original Zippto Night Owl v1.1 ZIP. Check version and hash.')
        with zipfile.ZipFile(archive) as z:
            for name in [f'{t}.csv' for t in TABLES] + ['cost_sheet.json']:
                Path('tmp/raw',name).write_bytes(z.read(name))
    db=duckdb.connect(config={'threads': 3})
    db.execute(Path('sql/ledger.sql').read_text())
    audit=db.execute(Path('sql/audit.sql').read_text())
    checks=dict(zip([f[0] for f in audit.description],audit.fetchone()))
    for key in ('zone_mismatch','conflicting_ids','invalid_refunds','invalid_deliveries'):
        assert checks[key]==0, (key,checks[key])
    assert checks['unique_events']==sum(checks[k] for k in ('tests','cancellations','refunds','delivered'))
    assert db.sql('select count(distinct order_id) from clean').fetchone()[0]==checks['delivered']
    assert db.sql('select count(*),count(distinct customer_id) from assignment').fetchone()==(42000,42000)
    assert db.sql('select count(*) from assignment full join users using(customer_id) where assigned_at is null or signup_date is null').fetchone()[0]==0
    assert db.sql('select count(*),min(ts)::date,max(ts)::date from clean').fetchone()[0]==316981
    assert checks['store_nights']==896
    assert abs(db.sql('select sum(store_cost) from ledger').fetchone()[0]-checks['fixed'])<.0001
    save('audit',checks)
    print(checks)
    sql=queries()
    assert len(sql)==12
    answers={}
    for i,query in enumerate(sql,1):
        cur=db.execute(query)
        rows=cur.fetchall()
        if i==12:
            result=dict(zip([f[0] for f in cur.description],rows[0]))
        elif i==2:
            result=dict(rows)
        elif i in (4,5,6,9):
            result={band.lower():value for band,value in rows}
        else:
            result=rows[0][0]
        answers[f'Q{i}']=result
    save('answers',answers)
    for name,q in {
        'economics':"""SELECT city, band, sum(n) AS orders, sum(gmv) AS gmv,
           sum(discount) AS discount, sum(delivery_fee) AS fee, sum(refund) AS refund,
           sum(revenue) AS revenue, sum(rider) AS rider, sum(pack) AS packaging,
           sum(variable_cm) AS variable_cm, sum(store_cost) AS store_cost, sum(cm) AS cm,
           sum(cm)/sum(n) AS cm_per_order, sum(cm-.22*refund)/sum(n) AS refund_adjusted
           FROM ledger GROUP BY GROUPING SETS ((city,band),(band)) ORDER BY band,city""",
        'hourly':"""SELECT city,band,hr,count(*) AS orders,sum(gmv) AS gmv,
           sum(discount) AS discount,sum(delivery_fee) AS fee,sum(revenue) AS revenue,
           sum(rider) AS rider,sum(pack) AS packaging,sum(store_cost) AS store_cost,
           sum(cm) AS cm,avg(cm) AS cm_per_order FROM launch GROUP BY ALL ORDER BY city,hr""",
        'city_aliases':"""SELECT r.city AS original,s.city AS canonical,count(*) AS raw_rows
           FROM raw r JOIN stores s USING(store_id) GROUP BY ALL ORDER BY canonical,original"""
    }.items():
        db.sql(q).df().round(6).to_csv(f'output/{name}.csv',index=False)
    # No hourly allocation is defined for unoccupied nights. The ledger above
    # handles these explicitly and the v1.1 dashboard must tie back to that ledger.
    assert checks['empty_nights']==0, 'Define display of unassigned costs before updating the dashboard'
    db.execute(Path('sql/dashboard.sql').read_text())
    roll=Path('sql/repeat.sql').read_text()
    windows={'Pre':'NOT post','Post':'post','All':'true'}
    windows.update({f'W{i:02}':f"wk='W{i:02}'" for i in range(1,17)})
    for period, window in windows.items():
        db.execute(roll.format(period=period,window=window))
    db.execute("COPY (FROM rollup ORDER BY ALL) TO 'data/repeats.parquet' (FORMAT PARQUET)")
    db.close()


if __name__=='__main__':
    build(sys.argv[1] if len(sys.argv)>1 else None)
