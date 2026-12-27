"""Pair each answer with the SQL that generated it in the web app, report and Markdown."""
import json
from pathlib import Path
from build import queries,save

def answer_table():
    a = json.loads(Path('output/answers.json').read_text())
    policy = json.loads(Path('output/policy.json').read_text())
    q7 = policy['all'][a['Q7']]
    questions = [
        'Clean deliveries across all 16 weeks', 'Net GMV since launch, ranked by city',
        'Night share of deliveries since launch', 'Average order value', 'Delivered within promise',
        'Contribution per order', 'Lowest night contribution per order', 'Night repeat rate',
        'Refunded GMV as a share of GMV', 'Duplicate events removed', 'Raw UTC timestamps',
        'Night orders per assigned user and lift']
    def pair(key, pct=False):
        row = a[key]
        return '  |  '.join(b.title()+(' {:.4f}%'.format(row[b]) if pct else ' ₹{:,.2f}'.format(row[b]))
                           for b in ['night','day']).replace('₹-', '−₹')
    answers = [
        f"{a['Q1']:,} delivered orders",
        '  |  '.join(f'{i}. {k} ₹{v:,.2f}' for i,(k,v) in enumerate(a['Q2'].items(),1)),
        f"{a['Q3']:.4f}%", pair('Q4'),pair('Q5',True),pair('Q6'),
        f"{a['Q7']}  |  −₹{abs(q7['actual_cm']/q7['orders']):.2f} per order",
        f"{a['Q8']:.4f}% of night buyers",pair('Q9',True),f"{a['Q10']:,} rows",
        f"{a['Q11']:,} rows",
        "Free {free_delivery:.6f}  |  Control {control:.6f}  |  Lift +{lift_pct:.4f}%".format(**a['Q12'])]
    table=[dict(id=f'Q{i}',question=question,answer=answer,sql=query.strip())
           for i,(question,answer,query) in enumerate(zip(questions,answers,queries(),strict=True),1)]
    save('answer_table',table)
    lines=['# Answer table','', 'Run `sql/ledger.sql` in DuckDB first. The launch window is 28 September to 22 November 2026 IST. Q1, Q10 and Q11 use the full file.','',
           '| # | Question | Answer | Executable DuckDB SQL |','|---|---|---|---|']
    for row in table:
        sql=' '.join(row['sql'].split())
        ans=row['answer'].replace('  |  ','<br>')
        lines.append(f"| {row['id']} | {row['question']} | {ans} | `{sql}` |")
    Path('output/answers.md').write_text('\n'.join(lines)+'\n',encoding='utf8')

if __name__=='__main__':
    answer_table()
