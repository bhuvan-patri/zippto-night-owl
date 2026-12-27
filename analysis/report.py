"""Generate the public report. Narrative applies specifically to the v1.1 release."""
from layout import Book,L,R,N,T,CORAL,MUT,INK,LIGHT,RULE,WHITE,MINT,width,wrap
from pathlib import Path
import json
import pandas as pd


def read(name):
    return json.loads(Path('output',name+'.json').read_text(encoding='utf8'))


def num(x,digits=0):
    return f'{x:,.{digits}f}'.replace('-','−')


def ci(v,digits=2):
    return f"{num(v['lo'],digits)} to {num(v['hi'],digits)}"


def pvalue(p):
    return '<0.001' if p<.001 else f'{p:.3f}'


def report():
    d=Book('output/pdf/Zippto-Night-Owl.pdf','Zippto Night Owl | A paid pilot for Bengaluru')
    e=read('experiment')
    a=read('audit')
    p=read('policy')
    f=read('forecast')
    answers=read('answer_table')
    econ=pd.read_csv('output/economics.csv')
    assert a['delivered']==316981 and a['night_orders']==29343
    assert p['totals']['all']['actual_cm']==-631513.43 and f['total_orders']==14152
    assert round(e['effects']['frequency']['lift_pct'],2)==14.85
    d.page('01    /    CFO memo     •     One page','End the waiver. Test paid nights in Bengaluru.',
           'To the CFO and Growth lead    /    First eight weeks of night service    /    28 September to 22 November 2026')
    d.stats(146,[('−₹631,513','Night contribution'),('−₹21.52','Per night order'),('+14.85%','Order lift from free delivery')])
    d.heading(256,'Approve a four-week paid pilot and freeze expansion')
    d.para(278,'Restore the ₹25 fee. Keep Bengaluru open for a measured pilot. Test a lower-cost schedule in Mumbai. For Gurugram and Hyderabad, verify which overnight costs can be avoided before pausing or consolidating shifts. Keep daytime service unchanged.')
    for i,(head,body) in enumerate([
        ('Volume falls short of the night bill',
         '29,343 night orders earned ₹48.71 each before stores. The ₹2,060,800 operating bill absorbed ₹70.23 per delivery. A store averaged 32.75 orders per night against 47.22 needed at the observed mix. Day orders earned ₹97.17 each.'),
        ('Free delivery costs more than the extra orders earn',
         'The randomized waiver raised orders per assigned user, but reduced night contribution by ₹12.48 per user (95% interval −₹14.16 to −₹10.80). Conversion barely moved. Weekly order lift fell from 22.37% in the first half to 7.46% in the second.'),
        ('Price alone is unlikely to rescue the full network',
         'At the paid group’s observed behavior, eight weeks across all four cities would still lose an estimated ₹368,029. Bengaluru alone would earn ₹75,430. A 10% drop in that city’s variable contribution still leaves ₹16,367.')]):
        y=353+i*100
        d.rect(L,y-14,25,25,MINT,6)
        d.text(L+8,y+3,str(i+1),11,'B',T)
        d.text(L+38,y,head,12,'B',N)
        d.para(y+19,body,10.6,14.8,L+38,490)
    d.note(650,'Pilot decision and risks',
           'Continue only if paid nights cover the full store bill, with on-time delivery at least 80% and refunds no higher than 3% of GMV. These are proposed guardrails. Check capacity and shift contracts. Randomization tested the fee. Use matched store-week switchbacks to measure closure, displacement and lost daytime demand.',111)
    d.text(L,784,'Measured contribution uses the supplied cost sheet. Scenario estimates assume a stable service footprint.',9,'R',MUT)

    d.page('02    /    Data quality','How 340,249 rows became 316,981 deliveries',
           'The order file mixes sales, cancellations and adjustments. Count a row once in the waterfall below. Time and city corrections can overlap with any row.')
    d.table(164,['Step','Before','Removed','After'],[
        ['Deduplicate normalized event IDs','340,249','3,702','336,547'],
        ['Remove test events','336,547','900','335,647'],
        ['Exclude other cancellations','335,647','8,661','326,986'],
        ['Move refunds to their sales','326,986','10,005','316,981'],
        ['Restrict to launch and later for Q2–9, Q12','316,981','143,255','173,726']],
        [282,82,82,82],28,10.3,(4,))
    d.heading(363,'Corrections that change the answer')
    for i,(k,v) in enumerate([
        ('City · 102,359 raw aliases',
         'Replace 13 raw labels with four store cities. This corrects 95,247 kept deliveries. Every customer and rider city agrees. BLR, Bangalore and trailing spaces all resolve through store ID.'),
        ('Clock · 102,224 UTC rows',
         'All Z stamps match legacy_pos. Add 330 minutes only to these. The correction switches 15,602 delivery bands and moves 171 deliveries past launch. Treating UTC as local counts 23,837 nights.'),
        ('Duplicate · 3,702 copies',
         'Only 1,133 rows are literal repeats. Normalize time and city, check zero conflicting versions, then keep one per full event ID. Retain the refund suffix until this step is complete.'),
        ('Refund · 10,005 adjustments',
         'Strip the terminal -R and join to the original sale. No orphan or oversized refunds. Of 5,677 refunded launch sales, 2,816 refunds posted in the other band. Another 33 postings follow pre-launch sales.'),
        ('Status · raw overlap',
         'Raw flags mark 917 tests, 8,793 cancellations and 10,128 refunds. Deduplication and removing tests first explain why the waterfall removes different counts. No kept delivery fails the audit checks.')]):
        y=392+i*64
        d.text(L,y,k,10.2,'B',T)
        d.para(y,v,9.9,13.4,213,357)
    d.note(707,'Use the sales calendar',
           '36 refunds posted after 22 November. Extending trading dates to the last refund would add a fictitious 57th night. The sale date determines the cohort, city, band and rider cost.',76)

    d.page('03    /    Unit economics','Each night order is ₹21.52 short',
           'Contribution per delivered order, in rupees. Night covers 00:00 up to 04:00 IST. Day covers the remaining hours. The launch date is inclusive.')
    totals=econ[econ.city.isna()].set_index('band')
    def pair(key):
        return [num(totals.loc[k,key]/totals.loc[k,'orders'],2) for k in ['Night','Day']]
    rows=[]
    for title,key in [('GMV','gmv'),('Less discount','discount'),('Plus delivery fee','fee'),
                      ('Net revenue','revenue'),('Less rider','rider'),('Less packaging','packaging'),
                      ('Before store cost','variable_cm'),('Less store cost','store_cost'),('Contribution','cm')]:
        rows.append([title]+pair(key))
    d.table(158,['Per order · ₹','Night  /  29,343','Day  /  144,383'],rows,[242,143,143],22,10.4,(4,9))
    d.para(399,'Revenue = 22% × (GMV − discount) + delivery fee. Rider cost is ₹58 from midnight, ₹42 at 04–05 and 22–23, and ₹34 at 06–21. Packaging costs ₹7. Figures use unrounded inputs.',10.2,14.5,color=MUT)
    d.heading(459,'The city with the biggest unit loss differs from the biggest cash loss')
    cities=['Bengaluru','Mumbai','Gurugram','Hyderabad']
    actual=econ.dropna(subset=['city']).set_index(['city','band'])
    city_rows=[]
    for city in cities:
        k=actual.loc[city,'Night']
        city_rows.append([city,num(k.orders),num(k.variable_cm/k.orders,2),num(k.store_cost/k.orders,2),
                          num(k.cm_per_order,2),num(k.cm),num(actual.loc[city,'Day'].cm_per_order,2)])
    d.table(475,['City','Orders¹','Pre-store ₹','Store ₹','CM/order ₹','Night CM ₹','Day CM/ord ₹'],city_rows,
            [88,59,76,62,80,82,81],25,9.5,(4,))
    d.para(618,'¹ Night deliveries. Pre-store, store and CM/order columns refer to night orders. Hyderabad ranks last per delivery. Gurugram lost the most cash. Full city and hour detail is in output/hourly.csv.',9.7,13.5,color=MUT)
    d.para(665,'16 stores × 56 nights × ₹2,300 = ₹2,060,800. Divide each bill across deliveries at that store on that date. Empty nights carry a cost-only row. All 896 store-nights were occupied.',10.7,15.3)
    d.note(709,'What if refunds also reduce merchandise margin?',
           'The supplied revenue rule excludes a separate refund deduction. Q2 and Q9 include refunds. Clawing back 22% of refunded GMV changes night CM to −₹24.36 and day CM to ₹94.88.',75)

    d.page('04    /    Randomized fee experiment','More orders, lower contribution per user',
           'The primary comparison follows the assigned group for all 42,000 users, including those with no orders. Differences are free delivery minus control over eight weeks.')
    d.table(159,['Group','Assigned','Buyers','Orders','Fee per order','Allocated CM/order'],[
        ['Control','20,902','4,426','13,589','₹25','−₹8.31'],
        ['Free delivery','21,098','4,542','15,754','₹0','−₹32.91']],[100,73,68,66,96,125],26)
    d.heading(265,'Assignment checks')
    d.para(285,'All customers have one assignment on 28 September. The 50/50 sample-ratio test gives p = 0.339. Fees match assignment on every night delivery. The largest absolute standardized baseline difference is 0.031. Pre-launch activity was 1.05 points higher in the free group (p = 0.0017) and tenure was 2.95 days shorter (p = 0.0088).',10.5,14.5)
    metrics=[('Orders / assigned','frequency',4),('Conversion (%)','conversion_pct',2),
             ('Orders / buyer¹','orders_per_buyer',3),('AOV (₹)','aov',2),
             ('Variable CM / assigned (₹)','variable_cm_user',2),('Variable CM / order (₹)','variable_cm_order',2),
             ('Fully loaded CM / user² (₹)','policy_cm_user',2),('2+ orders / assigned (%)³','repeat_itt_pct',2)]
    def effects(spec):
        result=[]
        for label,key,digits in spec:
            v=e['effects'][key]
            result.append([label,*[num(v[k],digits) for k in ['control','free_delivery','diff']],ci(v,digits),pvalue(v['p'])])
        return result
    d.table(359,['Night metric','Control','Free','Change','95% CI for change','p'],effects(metrics),
            [151,59,60,61,137,60],24,9.6,(1,5))
    d.para(595,'¹ Buyer-only ratios reflect who chose to order. ² A common ₹49.07 fixed cost per assigned account leaves the incremental effect unchanged. Actual delivery allocations appear in the top table. ³ Two or more night orders, even on one date. Percentage differences are in points.',9.7,13.8,color=MUT)
    d.heading(664,'How much confidence should we have?')
    d.para(685,'Frequency lift is 14.8550% (95% log-ratio interval 10.09% to 19.83%). Resampling users within arms 10,000 times gives 10.10% to 19.88%. Adjusting for city, tenure, pre-activity, order count and GMV gives +0.0969 orders and −₹12.49 per user, close to the unadjusted results.',10.5,15)
    d.para(751,'Intervals are pointwise, two-sided normal estimates. Ratio errors use user-level numerator and denominator covariance. Sensitivity regressions use separate slopes and HC2 errors. Other endpoints are exploratory.',9.6,13,color=MUT)

    d.page('05    /    Habit and spillovers','The order lift faded over eight weeks',
           'Each point compares orders per assigned account. The whiskers show pointwise 95% intervals for relative lift. A direct paired change test uses all weeks.')
    d.rect(L,159,528,218,LIGHT,8)
    def yy(v): return 327-v*3.05
    for val in [0,10,20,30,40,50]:
        d.rect(93,yy(val),453,.65,'#A3B6C8' if val==0 else RULE)
        d.text(82,yy(val)+3,str(val)+'%',8.8,'R',MUT,True)
    for i,row in enumerate(e['weekly']):
        x=114+i*58
        y=yy(row['lift_pct'])
        d.rect(x-.8,yy(row['lift_hi']),1.6,yy(row['lift_lo'])-yy(row['lift_hi']),'#4D928C')
        for k in ['lift_lo','lift_hi']:
            d.rect(x-4,yy(row[k]),8,1,T)
        d.rect(x-3.5,y-3.5,7,7,T,3.5)
        d.text(x-10,363,'W'+str(i+1),9,'B',N)
    d.heading(409,'A smaller effect is consistent with novelty')
    d.para(431,'The waiver added 0.01803 weekly orders per assigned user in weeks 1–4 (+22.37%) and 0.00611 in weeks 5–8 (+7.46%). For each user, subtract their early weekly average from their late average, then compare arms. The change was −0.01192 (95% CI −0.01593 to −0.00792, p < 0.001).',10.6,15)
    d.para(506,'Week 8 alone was −0.03% (95% CI −7.22% to +7.72%). Different effects over time could also reflect changes in demand or service. There is no post-waiver observation window to establish a lasting habit.',10.6,15)
    d.heading(574,'Did night buyers order more during the day?')
    d.table(590,['Group','People','Pre day orders/user','Post day orders/user','Change'],[
        ['Night buyers','8,968','3.454','3.439','−0.015'],
        ['Other assignees','33,032','3.399','3.437','+0.038']],[121,66,125,133,83],24,9.8)
    d.para(681,'Observed post-launch gap +0.0018 orders (95% CI −0.0694 to +0.0731). Night use is self-selected. The randomized fee contrast on day orders was +0.0326 (−0.0260 to +0.0912, p = 0.275).',10.2,14.2)
    d.note(720,'No clear evidence of a daytime offset',
           'Day plus night contribution changed by −₹7.47 per assigned user (95% CI −₹13.77 to −₹1.16, exploratory). The trial cannot isolate the effect of opening night service.',68)

    d.page('06    /    City policy','Where could paid nights cover costs?',
           'Scale each city’s paid-group variable contribution per assigned user to that city’s entire assigned population. Deduct the same ₹515,200 city bill. Repeat for free delivery.')
    data=p['all']
    d.table(160,['Eight-week CM · ₹','Observed','All pay ₹25','Paid 95% interval','All free'],
            [[city,num(data[city]['actual_cm']),num(data[city]['paid_cm']),
              ' to '.join(num(x) for x in data[city]['paid_ci95']),num(data[city]['free_cm'])] for city in cities]
            +[['Network','−631,513','−368,029','−424,256 to −311,802','−892,395']],
            [110,86,85,153,94],28,10,(1,5))
    d.para(349,'Pointwise customer-level intervals hold store costs and city sizes fixed. Scaling assumes no congestion, pricing spillovers or shifts in the population. City weighting explains the small difference from multiplying the pooled per-user estimate by 42,000.',10.4,14.7,color=MUT)
    d.heading(421,'What would overturn the decision?')
    d.table(438,['Paid scenario · ₹','Weeks 1–4','Weeks 5–8','Volume −10%','Volume +10%','Needed¹'],
            [[city,num(p['first'][city]['paid_cm']),num(p['last'][city]['paid_cm']),
              *[num(x) for x in data[city]['paid_stress']],num(data[city]['paid_break_even_pct'],2)+'%'] for city in cities],
            [111,77,79,93,92,76],25,9.6,(1,))
    d.para(584,'¹ Break-even orders as a share of modeled paid volume at constant mix. Both periods contain the same people. This is a time stability check. A new pilot would provide fresh evidence.',9.9,14,color=MUT)
    d.heading(642,'Act differently by city')
    d.para(665,'Bengaluru can give up 12.77% of modeled volume before breaking even. Mumbai needs only 1.20% growth, but its interval spans zero. Require evidence from a lower-cost paid roster before expanding there.',10.7,15)
    d.para(727,'Gurugram and Hyderabad need 78.46% and 69.29% more paid volume. Model avoidable staffing and supply costs first. If shifts are committed, closing could destroy positive variable contribution without saving the bill.',10.7,15)

    d.page('07    /    Demand forecast','Every tested demand path falls short',
           'Forecast the four weeks immediately following the sample, holding the 16 night stores and observed fee mix constant. This is a planning scenario for 23 November to 20 December 2026.')
    d.stats(157,[('14,152','Forecast night orders'),('5,225','Weekly break-even orders'),('−₹332,683','Four-week contribution')])
    d.heading(266,'A simple baseline won the rolling comparison')
    models={'last_week':'Repeat last week','trailing_three':'Trailing three weeks','expanding_mean':'All weeks to date',
            'linear_trend':'Linear trend','fading_waiver':'Fading fee effect'}
    d.table(283,['Model','MAE¹','WAPE²','Orders','Four-week CM ₹'],
            [[models[k],num(row['mae'],1),num(row['wape_pct'],2)+'%',num(f['model_totals'][k]),
              num(f['economics']['four_week_cm_by_model'][k])] for k,row in f['backtest'].items()],
            [160,70,78,89,131],24,10,(1,))
    d.para(447,'¹ Mean absolute error in orders. ² Sum of absolute errors divided by total actual orders. The fading model halves the latest excess over control every two weeks, a scenario assumption.',9.7,13.6,color=MUT)
    d.table(490,['Week beginning','Forecast','Lowest model','Highest model'],
            [[row['week_start'],num(row['orders']),num(row['model_min']),num(row['model_max'])] for row in f['forecast']],
            [163,111,127,127],23,10)
    d.para(627,'Train through weeks 4, 5, 6 and 7 and score available horizons up to four weeks. The ten comparisons reuse four target weeks. One complete replay predicted 14,240 against 14,280 actual orders. Starting one week earlier favors the fading model. The model range is not a confidence interval.',10.5,14.8)
    d.note(704,'A robust decision despite limited history',
           'The last four weeks earned ₹49.30 per order before stores. With a ₹257,600 weekly bill, even the high path of 14,672 orders loses ₹307,046. Eight weeks cannot identify holiday seasonality.',78)

    d.page('08    /    Method and AI judgment','Why use three levels of analysis?',
           'Compare approaches by their ability to reconcile all twelve answers, charge capacity once, measure a randomized effect and support an operating decision.')
    for i,(k,txt) in enumerate([
        ('1    Order-only accounting',
         'A quick order dashboard correctly measures GMV and service once sales are clean. Stopping at variable contribution would show +₹48.71 at night. Billing every store-night reverses the sign. A buyer-only comparison would also omit 33,032 assigned non-buyers.'),
        ('2    Buyer cohorts and before/after trends',
         'This shows that 7,687 of 8,968 night buyers ordered at least twice. Daytime demand differs by just 0.0018 orders. Selecting customers on adoption can bias inference, and every city launched at once. Use these comparisons to describe behavior.'),
        ('3    Linked sale, store-night and assigned-user records    /    Selected',
         'A sales ledger answers Q1–Q11. A complete cost calendar keeps idle nights. An assigned-user panel answers Q12 and estimates margin and novelty with valid denominators. Paid and free rollout scenarios then test how much the decision depends on demand.')]):
        y=165+115*i
        d.rect(L,y,528,104,MINT if i==2 else LIGHT,8)
        d.text(L+14,y+23,k,11.4,'B',T if i==2 else N)
        d.para(y+43,txt,10.4,14.2,L+14,499)
    d.heading(540,'Where AI helped and what it got wrong')
    d.para(561,'AI assisted with SQL, statistical analysis, verification scripts, the dashboard and report drafting. An early AI forecast used only literal row deduplication. It saw 29,565 night orders, 222 too many, and projected 14,260. Checking full event IDs exposed the error. Rebuilding the time series reduced the forecast to 14,152.',10.6,15)
    d.para(641,'A separate Python CSV and Decimal calculation reproduced the 12 SQL answers. Independent aggregation checked 102,615 hourly records and 4,392 buyer combinations. A synthetic empty store-night kept its ₹2,300 charge. A 10,000-draw user bootstrap checked the experiment interval.',10.6,15)
    d.note(714,'Reproduce the decision',
           'Run analysis/build.py on the v1.1 ZIP, then the experiment, forecast, policy and table scripts. Run tests/verify.py. The following answer tables use the same SQL as the dashboard.',73)

    for ix,(begin,end) in enumerate([(0,4),(4,8),(8,12)]):
        d.page(f'{9+ix:02}    /    Answer table',f'Q{begin+1}–Q{end}    /    '+['Orders and value','Service, margin and repeat','Refunds, audit and experiment'][ix],
               'Run sql/ledger.sql first in DuckDB. Launch covers 28 September to 22 November. Q1, Q10 and Q11 use all 16 weeks. Answers are rounded only for display.')
        y=162
        heights=[[111,182,118,135],[121,121,148,164],[119,95,95,262]][ix]
        for row,h in zip(answers[begin:end],heights):
            d.rect(L,y,528,h,LIGHT,8)
            d.rect(L,y,38,28,N,7)
            d.text(L+7,y+18,row['id'],10,'B',WHITE)
            d.text(L+48,y+19,row['question'],11,'B',N)
            ans=row['answer'].replace('  |  ','\n') if row['id']=='Q2' else row['answer']
            pos=d.para(y+43,ans,11.6,15,L+14,500,T,'B')
            d.rect(L+14,pos-4,500,.8,RULE)
            pos=d.para(pos+10,row['sql'],9.35,12.3,L+14,501,INK,'M')
            assert pos<=y+h+4,(row['id'],pos,y+h)
            y+=h+12
        assert y<=804
        d.text(L,784,'Source    /    sql/answers.sql     •     Full-precision values in output/answers.json',9,'R',MUT)
    d.save()


if __name__=='__main__':
    report()

