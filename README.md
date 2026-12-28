# Retail Inventory Planning: Finding a Hidden Promotion Cycle

How much should five stores stock each day when running out and overstocking cost different amounts? I built an
Excel model that answers this from 2.5 years of daily sales, with Python behind it to test that the numbers are right.

- **44% lower inventory cost** than a fixed daily stocking rule, tested on 18 months the model had not seen
- **2nd place in class**, scored against actual July 2015 demand
- **1.1 million units** planned across 5 stores and 31 days

**Start here:** [2-page report](docs/report.pdf) · [Slides](docs/presentation.pdf) · [Excel model](newsvendor_model.xlsx) · [Python code](solution.py)

## Skills shown

| Skill | Where to see it |
|---|---|
| **Excel modeling** | The main model: a live workbook where changing a cost recalculates every order |
| **Inventory optimization** | Each store's stock level balances its own cost of running out against its cost of leftovers |
| **Demand forecasting** | Daily forecasts from store, weekday, time of month, season and promotions |
| **Data analysis** | Found a promotion pattern that no column in the data shows, and ruled out factors that did not matter |
| **AI-assisted Python** | Backend check that matches all 155 Excel orders exactly and runs the 18-month test in seconds |

## Key finding

Sales switch between strong and weak weeks, usually every other week. No column in the data shows this; I inferred a
promotion cycle from the sales alone.

![Weekday sales by week, January to June 2015: promo weeks run at 1.19 times the weekday average, normal weeks at 0.77 times](docs/img/promo_cycle.png)

The history could not settle whether the second week of July would be a promo week (40% likely). Rather than bet on
one outcome, the plan hedges across both.

## Did it work?

Each month from January 2014 to June 2015 was planned using only earlier data, then scored on actual sales.

| Stocking rule | Cost per store per day | Change |
|---|---:|---:|
| Same rule every day | 671.5 | |
| + Day of week | 496.1 | −26% |
| + Day of month and month | 426.1 | −37% |
| + Promo cycle, betting on the likeliest week | 532.7 | −21% |
| **+ Promo cycle, hedged (final)** | **378.7** | **−44%** |

Betting on the promo cycle did worse than ignoring it, because a wrong guess is expensive. Hedging is what made the
finding useful.

## The July 2015 plan

Stores where running out is expensive carry extra stock. Stores where leftovers are expensive carry less.

| Store | Cost per unit left over | Cost per unit short | Expected demand | Planned units | Plan vs. expected |
|---|---:|---:|---:|---:|---:|
| 1 | 0.2 | 0.8 | 133,382 | 155,497 | +17% |
| 2 | 0.5 | 0.5 | 169,644 | 166,818 | −2% |
| 3 | 0.3 | 1.2 | 146,761 | 174,637 | +19% |
| 4 | 0.7 | 0.3 | 233,922 | 205,508 | −12% |
| 5 | 0.1 | 1.5 | 333,740 | 443,769 | +33% |

## Excel for the model, Python for the checks

**Excel is the main model.** It holds the sales history, the forecast and every order in live formulas, so anyone can
open it, change a cost and see the plan update.

**Python is the backend.** It recalculates the plan separately to confirm the Excel numbers, and runs the 18-month test
that is too heavy to keep live in a workbook. All 155 orders match exactly. I prompted an AI assistant to write this
code, which saved time and left more of it for the business question.

To run it yourself:

```
pip install -r requirements.txt
python solution.py
```

The script rebuilds the July 2015 plan in `submission.csv` and prints the backtest cost of the final model (378.7).

## How the model works

1. **Label past weeks** as promo or normal from their sales.
2. **Estimate the chance** that each July week is a promo week.
3. **Forecast demand** from store, weekday, promo status, day of month and month.
4. **Set each order** at the newsvendor critical fractile, `b / (b + h)`, of the combined promo and normal demand
   distributions, where `b` is the cost per unit short and `h` is the cost per unit left over.

To try it, open the workbook and change a cost on the `Inputs` sheet. Every order recalculates.

## Notes

- **Context:** course project for OPRE 4330, Global Logistics and Inventory Management, Fall 2026.
- **Credit:** the baseline demand forecast and the same-weekday demand distributions build on the reference solution
  provided in the course. The promo-cycle detection and hedged orders were added in this project.
- **What the code covers:** `solution.py` reproduces the plan and the final model's backtest. The comparison rules and
  the regression tests came from other scripts that are not in this repository; their results are saved in the workbook.
- **Cost of hedging:** a plan that bet fully on alternating promo weeks would have cost less in July 2015.
- **Other files:** [`submission.csv`](submission.csv) has the final daily orders, [`data/`](data) has the sales history
  as CSV files, and [`presentation.pptx`](docs/presentation.pptx) is the editable deck.
