"""
OPRE 4330 - Project 1: Data-Driven Feature-Based Newsvendor (improved solution)

Companion code to newsvendor_model.xlsx. The workbook computes the
July 2015 plan with live formulas; this script reproduces it exactly and runs
the out-of-sample backtest (which is too heavy to keep live in Excel).

Method
  0. Closed days -> order 0.
  1. Detect the hidden bi-weekly PROMO cycle from sales alone: a week is PROMO
     if its Mon-Fri sales / (store x weekday average) > 0.95.
  2. Forecast the promo calendar. Alternation continues, except that at a month
     boundary the chain can "double" (two promo weeks in a row). The doubling
     probability is estimated by the weekday class of the 1st of the month
     (Mon-Tue / Wed / Thu-Sun) with a Laplace prior; mid-month breaks use a
     seasonal hazard. Both are estimated only from data before the cutoff.
  3. Demand baseline  mu = base x f(store, weekday, promo) x f(day-of-month) x f(month),
     fitted with 3 backfitting passes (ratio-to-average); 12-month window.
  4. r = Sales / mu; empirical distribution per store x weekday.
  5. Order Q = b/(b+h) quantile of the mixture p*F(promo) + (1-p)*F(normal).

Usage: python solution.py   (reads data/, writes submission.csv)
"""
import argparse
from pathlib import Path
import numpy as np, pandas as pd

H = {1: .2, 2: .5, 3: .3, 4: .7, 5: .1}
B = {1: .8, 2: .5, 3: 1.2, 4: .3, 5: 1.5}
CF = {s: B[s] / (B[s] + H[s]) for s in H}
WINDOW, THRESH, ITERS, WINTER = 12, 0.95, 3, {11, 12, 1}


def load(data):
    tr = pd.read_csv(data / 'train.csv', index_col=0, parse_dates=['Date'])
    te = pd.read_csv(data / 'test.csv', index_col=0, parse_dates=['Date'])
    for d in (tr, te):
        d['dom'] = d.Date.dt.day; d['Month'] = d.Date.dt.month
        d['wk'] = d.Date - pd.to_timedelta(d.Date.dt.day_of_week, unit='D')
    return (tr.sort_values(['Store', 'Date']).reset_index(drop=True),
            te.sort_values(['Store', 'Date']).reset_index(drop=True))


# ---------------------------------------------------------------- promo cycle
def label_promo(hist):
    o = hist[hist.Open == 1]
    r = o.Sales / o.groupby(['Store', 'DayOfWeek']).Sales.transform('mean')
    wd = o.DayOfWeek <= 5
    return (r[wd].groupby(o.wk[wd]).mean() > THRESH).astype(int)


def first_monday(d):
    return d + pd.Timedelta(days=(7 - d.day_of_week) % 7)


def wd_class(d):
    return 'MonTue' if d.day_of_week <= 1 else ('Wed' if d.day_of_week == 2 else 'ThuSun')


def doubling_prob(lab, cutoff):
    cls, k, n = wd_class(cutoff), 0, 0
    for p in pd.period_range('2013-02', (cutoff - pd.Timedelta(days=1)).to_period('M'), freq='M'):
        fm = first_monday(p.start_time); prev = fm - pd.Timedelta(weeks=1)
        if prev not in lab.index or fm not in lab.index or fm + pd.Timedelta(days=4) >= cutoff:
            continue
        if lab[prev] == 1 and wd_class(p.start_time) == cls:
            n += 1; k += int(lab[fm] == 1)
    return (k + 1) / (n + 2), k, n


def inner_hazard(lab, cutoff):
    idx = sorted(lab.index); br = n = 0
    for a, b in zip(idx[:-1], idx[1:]):
        if b + pd.Timedelta(days=4) >= cutoff or b <= first_monday(b.replace(day=1)):
            continue
        if (b.month in WINTER) != (cutoff.month in WINTER):
            continue
        n += 1; br += int(lab[a] == lab[b])
    return (br + 0.5) / (n + 1)


def promo_prob(lab, cutoff, weeks):
    last = lab.index.max(); pl = lab[last]
    alt = {w: (pl if ((w - last).days // 7) % 2 == 0 else 1 - pl) for w in weeks}
    fm = first_monday(cutoff)
    conflict = fm != last and alt.get(fm, 1) == 0
    p, _, _ = doubling_prob(lab, cutoff); h = inner_hazard(lab, cutoff)
    out = {}
    for w in weeks:
        if conflict and w >= fm:
            q = p if ((w - fm).days // 7) % 2 == 0 else 1 - p
        else:
            q = float(alt[w])
        if w > fm:
            q = 0.5 + (q - 0.5) * (1 - 2 * h) ** ((w - fm).days // 7)
        out[w] = q
    return out


# ---------------------------------------------------------------- demand model
def wquantile(vals, wts, p):
    o = np.argsort(vals); v = np.asarray(vals)[o]; c = np.cumsum(np.asarray(wts)[o]); c /= c[-1]
    return float(v[np.searchsorted(c, p - 1e-12)])


def fit_predict(hist, fut, cutoff, return_parts=False):
    lab = label_promo(hist)
    hist = hist.copy(); fut = fut.copy()
    hist['P'] = hist.wk.map(lab).fillna(0).astype(int)
    pw = promo_prob(lab, cutoff, sorted(set(fut.wk) - set(lab.index)))
    fut['pP'] = [float(lab[w]) if w in lab.index else pw[w] for w in fut.wk]
    Ho = hist[hist.Open == 1].copy(); Ho['K'] = Ho.DayOfWeek * 10 + Ho.P
    rec = Ho[Ho.Date >= cutoff - pd.DateOffset(months=WINDOW)]
    stores = sorted(rec.Store.unique())
    base = {s: rec[rec.Store == s].Sales.mean() for s in stores}
    fk = {s: pd.Series(1.0, index=sorted(rec.K.unique())) for s in stores}
    fdom = pd.Series(1.0, index=range(1, 32)); fmon = pd.Series(1.0, index=range(1, 13))

    def mu(df, skip=None, K=None):
        K = df.K.values if K is None else K
        m = df.Store.map(base).values.astype(float)
        if skip != 'k': m = m * np.array([fk[s].get(k, 1.0) for s, k in zip(df.Store, K)])
        if skip != 'dom': m = m * df.dom.map(fdom).values
        if skip != 'mon': m = m * df.Month.map(fmon).values
        return m

    for _ in range(ITERS):
        r = rec.Sales.values / mu(rec, 'k')
        for s in stores:
            ms = (rec.Store == s).values
            fk[s] = pd.Series(r[ms]).groupby(rec.K.values[ms]).mean()
        r = rec.Sales.values / mu(rec, 'dom')
        f = pd.Series(r).groupby(rec.dom.values).mean()
        ext = pd.concat([f, f, f]).rolling(3, center=True, min_periods=1).mean()
        f = pd.Series(ext.values[len(f):2 * len(f)], index=f.index); fdom = f / f.mean()
        r = Ho.Sales.values / mu(Ho, 'mon')
        f = pd.Series(r).groupby(Ho.Month.values).mean(); fmon = f / f.mean()

    R = pd.DataFrame({'Store': rec.Store.values, 'dow': rec.DayOfWeek.values, 'r': rec.Sales.values / mu(rec)})
    mP = mu(fut, K=(fut.DayOfWeek * 10 + 1).values); mN = mu(fut, K=(fut.DayOfWeek * 10).values)
    Q = []
    for i, t in enumerate(fut.itertuples()):
        if t.Open == 0:
            Q.append(0.0); continue
        x = R.r[(R.Store == t.Store) & (R.dow == t.DayOfWeek)].values; p = t.pP
        vals = np.r_[x * mP[i], x * mN[i]]
        wts = np.r_[np.full(len(x), p / len(x)), np.full(len(x), (1 - p) / len(x))]
        Q.append(wquantile(vals, wts, CF[t.Store]))
    fut['Q'] = Q; fut['muP'] = mP; fut['muN'] = mN
    fut['ED'] = np.where(fut.Open == 0, 0, fut.pP * mP + (1 - fut.pP) * mN)
    if return_parts:
        return fut, dict(lab=lab, base=base, fk=fk, fdom=fdom, fmon=fmon, R=R)
    return fut


def nv_cost(Q, D, S):
    return np.array([H[s] * max(q - d, 0) + B[s] * max(d - q, 0) for q, d, s in zip(Q, D, S)])


def backtest(tr, months):
    out = []
    for y, m in months:
        c0 = pd.Timestamp(y, m, 1); c1 = c0 + pd.offsets.MonthBegin(1)
        f = fit_predict(tr[tr.Date < c0], tr[(tr.Date >= c0) & (tr.Date < c1)], c0)
        out.append(pd.DataFrame({'ym': f'{y}-{m:02d}', 'Store': f.Store.values,
                                 'cost': nv_cost(f.Q, f.Sales, f.Store)}))
    return pd.concat(out)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--data', default='data'); ap.add_argument('--out', default='.')
    a = ap.parse_args(); data, out = Path(a.data), Path(a.out)
    tr, te = load(data)
    cutoff = pd.Timestamp('2015-07-01')
    plan, parts = fit_predict(tr, te.assign(Sales=np.nan), cutoff, return_parts=True)
    p, k, n = doubling_prob(parts['lab'], cutoff)
    print(f'Doubling probability (Wed-start month): {p:.3f}  ({k}/{n} past cases)')
    print(plan.drop_duplicates('wk')[['wk', 'pP']].to_string(index=False))

    plan['Inventory Level'] = np.where(plan.Open == 0, 0, plan.Q.round()).astype(int)
    sub = pd.read_csv(data / 'submission_template.csv', parse_dates=['Date']).drop(columns=['Inventory Level'])
    sub = sub.merge(plan[['Store', 'Date', 'Inventory Level']], on=['Store', 'Date'], how='left')
    assert len(sub) == 155 and sub['Inventory Level'].notna().all()
    sub['Date'] = sub.Date.dt.strftime('%Y-%m-%d'); sub.to_csv(out / 'submission.csv', index=False)
    print(plan.groupby('Store')[['ED', 'Inventory Level']].sum().round(0))

    months = {'18 months': [(2014, m) for m in range(1, 13)] + [(2015, m) for m in range(1, 7)],
              'summer': [(2014, 6), (2014, 7), (2014, 8), (2015, 6)], 'July 2014': [(2014, 7)]}
    for name, ms in months.items():
        bt = backtest(tr, ms).groupby('Store').cost.mean()
        print(f'Backtest {name:10s}: avg cost/store-day {bt.mean():.1f}  by store {bt.round(1).tolist()}')


if __name__ == '__main__':
    main()
