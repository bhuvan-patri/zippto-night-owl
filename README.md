# Zippto Night Owl

**A night order earns ₹48.71 before the store bill and loses ₹21.52 after it.** Charging the ₹25 fee improves the outlook. Bengaluru is the only city whose paid scenario stays positive in both four-week periods and with a 10% drop in variable contribution.

[Live Streamlit dashboard](https://bhuvan-patri.github.io/zippto-night-owl/) · [Read the CFO memo and report](output/pdf/Zippto-Night-Owl.pdf) · [12 answers with SQL](output/answers.md) · [Open the Streamlit source](streamlit_app.py)

## Decision

| Measure | Result | Interpretation |
|---|---:|---|
| Night volume | 29,343 of 173,726 | 16.89% of delivered orders since launch |
| Night contribution | −₹631,513 | All 896 store-nights charged |
| Orders per assigned user | 0.746706 free vs 0.650129 control | +14.85% lift, 95% CI +10.09% to +19.83% |
| Night contribution change per assigned user | −₹12.48 | 95% CI −₹14.16 to −₹10.80 |
| Four-week baseline | 14,152 deliveries | Estimated −₹332,683 at the recent unit mix |

End the blanket waiver. Test paid nights in Bengaluru, pilot a lower-cost schedule in Mumbai, and confirm which costs can be avoided in Hyderabad and Gurugram before cutting hours. The experiment identifies the effect of a fee waiver while the service operates. An opening or closing decision needs its own test.

## Explore the dashboard

Use Python 3.12 and run from the repository root.

```sh
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

The dashboard uses two aggregate Parquet files. It requires no source ZIP, account, secrets, paid API or external model. Performance opens on nights since launch. Filter by city, hour band, week and experiment arm. Pick a city to drill into stores. Select a week to see daily orders. Download the current breakdown or open Evidence for all twelve queries and the report.

The fee experiment and city scenarios use their stated full populations. Adjust a scenario to see when a paid network covers its costs. The rule-based English chat supports one grouping at a time and inherits the current filters. Try “Why are night orders losing money?”, “Compare day and night AOV in Mumbai”, “Night repeat rate by group” or “Q12”.

## Reproduce from the original files

Download the [organizer’s v1.1 ZIP](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip). The build checks its SHA-256 and extracts only required data into a local scratch folder. The source archive is excluded from version control.

```sh
python -m pip install -r analysis/requirements.txt
python analysis/build.py "path/to/zippto_night_owl_v1.1.zip"
python analysis/experiment.py
python analysis/policy.py
python analysis/forecast.py
python analysis/table.py
python tests/verify.py
python -m unittest discover -s tests
python analysis/report.py
```

The included PDF uses Segoe UI and Consolas on Windows. The report script also supports DejaVu Sans and Mono on Linux. Its narrative is specific to v1.1. The last step is only needed to regenerate the supplied PDF.

## From source to decision

| Question | Method and evidence |
|---|---|
| What counts as a sale? | [Ledger](sql/ledger.sql) normalizes Z timestamps to IST and city through store IDs, checks full event IDs, retains delivered non-tests and joins signed adjustments to their original sale. [Quality counts](output/audit.json) and [aliases](output/city_aliases.csv) |
| Did nights cover costs? | [City bridge](output/economics.csv) and [hourly bridge](output/hourly.csv) apply 22% × (GMV − discount) + fee, then subtract rider, packaging and the entire scheduled store bill. Refunds affect net GMV and Q9. A separate sensitivity reverses 22% of refunded GMV. |
| Did free delivery help? | [Experiment](analysis/experiment.py) retains all assigned accounts. User-level ratio errors, a bootstrap and baseline adjustment check the result. [Full estimates](output/experiment.json) |
| What if everyone paid? | [City estimates](output/policy.json) scale arm-specific behavior to city populations at unchanged capacity. These scenarios assume stable mix and no spillovers. |
| What happens next? | [Forecast](output/forecast.json) compares five methods at rolling origins. One full four-week replay is available. The choice of model changes under an earlier start. All five imply a loss. |
| How are non-additive metrics handled? | [Buyer rollups](sql/repeat.sql) count distinct buyers over the exact selection before computing repeat. No customer identifiers are required by the app. |
| Where can a result be challenged? | [All SQL](sql/answers.sql), [unrounded results](output/answers.json), [independent Decimal calculation](tests/independent.py), [reconciliation tests](tests/verify.py) and the AI judgment discussion on page 8. |

All monetary figures are INR. W01 starts 3 August 2026. W09 starts 28 September. The final sales date is 22 November. Midnight is inclusive and 04:00 is exclusive.

