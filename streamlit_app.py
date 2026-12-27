"""Zippto Night Owl. Run with streamlit run streamlit_app.py."""
import base64
import json
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from metrics import ARMS, BANDS, CITIES, PERIODS, MEASURES, select, customers, group

st.set_page_config(page_title="Night Owl · Zippto", page_icon="🌙", layout="wide")
st.html('<style>' + Path('dashboard.css').read_text(encoding='utf8') + '</style>')
# On Pages the app runs in a browser worker without Streamlit's media server.
BROWSER = sys.platform == 'emscripten'
SITE = 'https://bhuvan-patri.github.io/zippto-night-owl/'
NAVY, TEAL, LOSS = '#18365A', '#087F75', '#D15A48'


@st.cache_data
def inputs():
    return pd.read_parquet('data/facts.parquet'), pd.read_parquet('data/repeats.parquet')


def read(name):
    return json.loads(Path('output', name+'.json').read_text(encoding='utf8'))


def cash(x, digits=2):
    return ('−' if x < 0 else '') + f'₹{abs(x):,.{digits}f}'


def intro(kicker, title, detail, total, label):
    st.html(f"""<section class="decision"><div><div class="tag">{kicker}</div>
      <b>{title}</b><div class="hint">{detail}</div></div>
      <div><div class="total">{total}</div><div class="hint">{label}</div></div></section>""")


def bars(values, money=True):
    # A common zero makes mixed-sign city and store comparisons meaningful.
    low, high = min(0,min(values)), max(0,max(values))
    scale = max(1e-9, high-low)
    origin = -100*low/scale
    rows = []
    for label, value in values.items():
        left = origin + 100*min(0,value)/scale
        width = abs(value)*100/scale
        color = TEAL if value>=0 else LOSS
        text = cash(value) if money else f'{value:,.0f}'
        rows.append(f"""<div class="barrow"><span>{label}</span><div class="track">
          <div style="left:{left}%;width:{width}%;background:{color}"></div></div>
          <span class="num">{text}</span></div>""")
    st.html('<div class="bars">'+''.join(rows)+'</div>')


def visual(chart, height=192):
    chart = (chart.properties(height=height).configure_view(stroke=None)
             .configure_axis(gridColor='#e9eff4', domain=False, ticks=False,
                             labelColor='#526580', titleColor='#526580', labelPadding=8))
    st.altair_chart(chart, width='stretch', theme=None)


def reset():
    st.session_state.update(city='All',store='All',period='Post',band='Night',arm='All',drill='city')


def pick(facts):
    columns = st.columns([1.1,1.1,1.4,1.15,1,.55],vertical_alignment='bottom')
    city = columns[0].selectbox('City',['All']+CITIES, key='city',
                               format_func=lambda x:'All cities' if x=='All' else x)
    band = columns[1].selectbox('Hour band',BANDS.keys(),key='band',format_func=BANDS.get)
    period = columns[2].selectbox('Week · IST',PERIODS.keys(),key='period',format_func=PERIODS.get)
    arm = columns[3].selectbox('Experiment group',ARMS.keys(),key='arm',format_func=ARMS.get)
    available = [] if city=='All' else sorted(facts.loc[facts.city.eq(city),'store'].unique())
    if st.session_state.get('store','All') not in ['All']+available:
        st.session_state.store='All'
    store = columns[4].selectbox('Store',['All']+available,key='store',disabled=not available,
                                format_func=lambda x:'All stores' if x=='All' else x,
                                help='Choose a city to inspect one of its stores.')
    columns[5].button('Reset',on_click=reset,width='stretch')
    return dict(city=city,store=store,period=period,arm=arm,band=band)


def trend(rows):
    one_week = rows.week.nunique()==1
    part = group(rows,'dt' if one_week else 'week').reset_index()
    part['Period'] = pd.to_datetime(part.dt).dt.strftime('%d %b') if one_week else part.week
    st.subheader('Daily orders' if one_week else 'Weekly orders')
    chart = alt.Chart(part).encode(
        x=alt.X('Period:N',sort=None,title=None,axis=alt.Axis(labelAngle=0)),
        y=alt.Y('Orders:Q',title=None,scale=alt.Scale(zero=True)),
        tooltip=['Period','Orders',alt.Tooltip('Margin/order:Q',format='.2f'),
                 alt.Tooltip('AOV:Q',format='.2f'),alt.Tooltip('On-time %:Q',format='.2f')])
    visual(chart.mark_bar(color=NAVY,cornerRadiusTopLeft=4,cornerRadiusTopRight=4))
    st.caption('Hover for order economics. W09 begins 28 Sep. Each week starts on Monday.')


def performance(rows, repeats, choices):
    if rows.empty:
        st.info('No deliveries in this selection. Night service started in W09 at stores 00 to 03 in each city. Try Reset.')
        return
    totals = rows[MEASURES].sum()
    n = totals.n
    buyers, again = customers(repeats, choices)
    per = totals.cm/n
    v = totals.variable_cm/n
    fixed = totals.store_cost/n
    title = f'Orders {"lose" if per<0 else "earn"} {cash(abs(per))} on average after store costs.'
    dates = f'{min(rows.dt):%d %b} – {max(rows.dt):%d %b %Y}'
    intro(f'{BANDS[choices["band"]]}  /  {dates}',title,
          f'{cash(v)} before store costs, less {cash(fixed)} in store costs per order.',
          cash(totals.cm,0),'Total contribution')
    tile_data = [
        ('Orders',f'{n:,.0f}',f'{buyers:,} buyers',''),
        ('Gross GMV',f'₹{totals.gmv/100000:,.2f}L' if totals.gmv>=1e5 else cash(totals.gmv,0),cash(totals.gmv,0) if totals.gmv>=1e5 else 'Before refunds',''),
        ('AOV',cash(totals.gmv/n),'GMV per order',''),
        ('Margin / order',cash(per),'After all listed costs','neg' if per<0 else 'pos'),
        ('Repeat rate',f'{100*again/buyers:.2f}%',f'{again:,} repeat buyers',''),
        ('On time',f'{100*totals.ontime/n:.2f}%',f'{totals.ontime:,.0f} on time','')]
    st.html('<div class="tiles">'+''.join(
        f'<div class="metric {style}"><span>{name}</span><strong>{value}</strong><small>{desc}</small></div>'
        for name,value,desc,style in tile_data)+'</div>')
    left,right = st.columns([1.2,1])
    with left.container(border=True):
        trend(rows)
    with right.container(border=True):
        dimension = 'city' if choices['city']=='All' else 'store' if choices['store']=='All' else 'week'
        st.subheader('Contribution per order by '+dimension)
        vals = group(rows,dimension)['Margin/order']
        bars(vals if dimension=='week' else vals.sort_values(ascending=False))
        st.caption('Choose a city, then a store, to narrow the entire view. Red indicates a loss.')
    first,second = st.columns([1,1.3])
    with first.container(border=True):
        st.subheader('From basket to contribution')
        lines = [('Gross GMV',totals.gmv),('Discount',-totals.discount),
                 ('Goods margin at 22%',.22*(totals.gmv-totals.discount)),
                 ('Delivery fee',totals.delivery_fee),('Net revenue',totals.revenue),
                 ('Rider',-totals.rider),('Packaging',-totals.pack),
                 ('Night store',-totals.store_cost),('Contribution',totals.cm)]
        st.html(''.join(f'<div class="lineitem {"em" if i in (4,8) else ""}"><span>{k}</span><span>{cash(x/n)}</span></div>'
                        for i,(k,x) in enumerate(lines)))
        st.caption(f'Per order. Refunds are {totals.refund/totals.gmv:.2%} of GMV. Net GMV is {cash(totals.gmv-totals.refund)}.')
    with second.container(border=True):
        st.subheader('Explore the underlying totals')
        labels = {'city':'City','store':'Store','hr':'Hour in IST','dt':'Date','week':'Week','arm':'Group','band':'Band'}
        key = st.selectbox('Break down by',labels.keys(),key='drill',format_func=labels.get,
                           index=1 if choices['city']!='All' else 0)
        table=group(rows,key)[['Orders','GMV','AOV','Margin/order','Margin','On-time %','Net GMV','Refund %']]
        table.index.name=labels[key]
        st.dataframe(table.round(2),width='stretch',height=245)
        data = table.to_csv(float_format='%.6f').encode()
        if BROWSER:
            # Pass the selected rows to the browser without uploading them.
            encoded = base64.b64encode(data).decode('ascii')
            st.html(f'<button class="export" data-csv="{encoded}">Download this breakdown</button>')
        else:
            st.download_button('Download this breakdown',data,
                               file_name='zippto-breakdown.csv',mime='text/csv')
    with st.expander('Definitions and allocation rules'):
        st.write('Night runs from midnight up to 04:00 IST, excluding 04:00. Repeat means two or more deliveries among buyers in this exact selection. On time includes equality. Before launch, groups refer to future assignment.')
        st.write('The cost sheet defines net revenue as 22% of discounted GMV plus the fee. Each enabled store pays ₹2,300 every night. Split this across that store’s nightly deliveries before filtering by group or hour. All 896 store-nights had orders. Arm-level allocations are descriptive. Use the experiment for treatment effects.')


def experiment():
    exp=read('experiment')
    e=exp['effects']
    intro('Randomized fee waiver  /  42,000 accounts','Free delivery bought more orders at a cost.',
          'Orders per assigned user rose 14.85%. The conversion difference was inconclusive.',
          '−₹12.48','Night contribution change per assigned user')
    left,right=st.columns([1.1,1])
    with left.container(border=True):
        st.subheader('Did the volume effect last?')
        chart=alt.Chart(pd.DataFrame(exp['weekly'])).encode(
            x=alt.X('week:O',title='Week since launch',axis=alt.Axis(labelAngle=0)),
            tooltip=['week:O',alt.Tooltip('lift_pct:Q',format='.2f'),alt.Tooltip('lift_lo:Q',format='.2f'),
                     alt.Tooltip('lift_hi:Q',format='.2f')])
        rule=chart.mark_rule(color='#8abcb8',strokeWidth=4).encode(y=alt.Y('lift_lo:Q',title='Lift (%)'),y2='lift_hi:Q')
        zero=alt.Chart(pd.DataFrame({'zero':[0]})).mark_rule(color=LOSS,strokeDash=[4,3]).encode(y='zero:Q')
        visual(zero+rule+chart.mark_line(color=TEAL,point=True).encode(y='lift_pct:Q'),222)
        st.caption('Weekly lift with 95% intervals. Weeks 1–4 averaged +22.37% versus +7.46% in weeks 5–8. Paired change in absolute weekly effects has p < 0.001.')
    with right.container(border=True):
        st.subheader('What changed for buyers?')
        st.write('Control paid ₹25 on all 13,589 night orders. All 15,754 free-delivery orders had a zero fee. Each arm includes every assigned account.')
        st.write('Night buyers placed 3.439 daytime orders on average. Other users placed 3.437. The randomized daytime difference was +0.033 orders per account, with a 95% interval from −0.026 to +0.091.')
        st.caption('The test compares prices while service is open. Closing stores would require a separate test.')
    keys={'frequency':'Night orders / assigned','conversion_pct':'Conversion (pp)','aov':'AOV (₹)',
          'variable_cm_user':'Variable CM / assigned (₹)','variable_cm_order':'Variable CM / order (₹)',
          'repeat_itt_pct':'2+ orders / assigned (pp)','day_post':'Day orders / assigned','total_cm_user':'Day + night CM / assigned (₹)'}
    table=[]
    for k,label in keys.items():
        v=e[k]
        table.append([label,*[round(v[x],4) for x in ('control','free_delivery','diff','lo','hi')],
                      '<0.001' if v['p']<.001 else f"{v['p']:.3f}"])
    st.dataframe(pd.DataFrame(table,columns=['Metric','Control','Free','Free − control','95% low','95% high','p']),
                 hide_index=True,width='stretch')
    st.caption('Customer-level, two-sided comparisons across the full eight weeks. Share levels are percentages and differences are percentage points. Fixed capacity is common to both policies. The test of 50/50 assignment gave p = 0.339.')


def decisions():
    p,fc=read('policy'),read('forecast')
    intro('Fee scenarios  /  28 Sep – 22 Nov','Test paid nights in Bengaluru first.',
          'The paid estimate is positive in both halves. Mumbai changes sign. The other cities lose even with a 10% uplift.',
          cash(p['totals']['all']['paid_cm'],0),'Estimated network CM if all paid ₹25')
    a,b=st.columns(2)
    case=a.radio('Fee scenario',['Everyone pays ₹25','Observed mix','Everyone free'],horizontal=True)
    mult=b.slider('Change in variable contribution at unchanged cost (%)',-30,30,0,5)
    key={'Everyone pays ₹25':'paid','Observed mix':'actual','Everyone free':'free'}[case]
    scenarios=[]
    for city in CITIES:
        row=p['all'][city]
        base=row[key+'_cm']
        scenarios.append([city,base,(base+row['fixed'])*(1+mult/100)-row['fixed'],row[key+'_break_even_pct']])
    results=pd.DataFrame(scenarios,columns=['City','Base CM (₹)','Scenario CM (₹)','Break-even volume (%)']).set_index('City')
    l,r=st.columns(2)
    with l.container(border=True):
        st.subheader('Eight-week contribution at selected volume')
        bars(results['Scenario CM (₹)'])
        st.write('Network total **'+cash(results['Scenario CM (₹)'].sum())+'**')
    with r.container(border=True):
        st.dataframe(results.round(2),width='stretch')
        st.caption('Break-even is the share of base volume needed at constant unit economics. Each city keeps four stores open. Rollouts use each arm’s per-assigned-user contribution scaled to that city’s population. Congestion and customer mix could change.')
    st.subheader('Four-week outlook under the observed fee mix')
    st.write('The last observed week gave the lowest rolling error. Repeating its 3,538 deliveries projects **14,152 night orders** and **−₹332,683** after costs. The fee controls above do not alter this baseline forecast.')
    forecast=pd.DataFrame(fc['forecast'])[['week_start','week_end','orders','model_min','model_max']]
    forecast.columns=['From','Through','Forecast','Lowest model','Highest model']
    st.dataframe(forecast,hide_index=True,width='stretch')
    st.caption('The range spans five models. Only one full four-week replay is available. With ₹49.30 before store costs per order, the network needs 5,225 orders a week.')


def ask(choices, facts, repeats):
    from ask import respond
    st.subheader('Ask the data')
    st.caption('A local, rule-based chat uses the filters above. Name a city, band or group to override it. Experiment and forecast answers keep their original scope.')
    examples=['Which city has the worst night margin per order?', 'Compare day and night AOV in Mumbai',
              'Did free delivery lift orders?', 'Forecast night orders']
    prompt=None
    for column,example in zip(st.columns(4),examples):
        if column.button(example,width='stretch'):
            prompt=example
    history=st.session_state.setdefault('history',[])
    if st.button('Clear conversation'):
        history.clear()
    with st.container():
        request=st.chat_input('Ask about orders, margin, refunds, repeat or Q1 to Q12',max_chars=400)
    prompt=request or prompt
    if prompt:
        history.append((prompt,respond(prompt,choices,facts,repeats)))
    for question,answer in reversed(history[-10:]):
        st.chat_message('user').text(question)
        st.chat_message('assistant').text(answer)


st.html("""<div class="brand"><div class="title"><div class="mark"><div class="moon"></div></div><div><div class="name">Zippto &nbsp; / &nbsp; Night Owl</div>
 <div class="sub">Delivery economics &nbsp; · &nbsp; 3 Aug to 22 Nov 2026</div></div></div>
 <div class="tag">India AI Open &nbsp; / &nbsp; Bhuvankumar Patri</div></div>""")
pages=['Performance','Fee experiment','City decisions','Ask the data','Evidence']
page=st.segmented_control('View',pages,default=pages[0],label_visibility='collapsed') or pages[0]
if page in ('Performance','Ask the data'):
    facts,repeats=inputs()
    choices=pick(facts)
    if page=='Performance':
        performance(select(facts,choices),repeats,choices)
    else:
        ask(choices,facts,repeats)
elif page=='Fee experiment':
    experiment()
elif page=='City decisions':
    decisions()
else:
    st.subheader('Trace the numbers')
    st.write('340,249 raw events → 336,547 unique IDs → 316,981 clean deliveries. The time conversion changes the day or night classification of 15,602 deliveries.')
    report=Path('output/pdf/Zippto-Night-Owl.pdf')
    if BROWSER:
        st.link_button('Open CFO memo and full report',SITE+report.as_posix())
    elif report.exists():
        st.download_button('Download CFO memo and full report',report.read_bytes(),report.name,'application/pdf')
    for row in read('answer_table'):
        with st.expander(row['id']+'  ·  '+row['question']):
            st.write(row['answer'])
            st.code(row['sql'],language='sql')
    if BROWSER:
        st.link_button('Open all 12 SQL queries',SITE+'sql/answers.sql')
    else:
        st.download_button('Download all 12 SQL queries',Path('sql/answers.sql').read_bytes(),'answers.sql')
