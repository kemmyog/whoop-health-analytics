# What drives my recovery? Two years of Whoop data

An end-to-end analytics project on my own wearable data: pulling it from the Whoop API, cleaning it into a SQLite database, modelling what drives daily recovery, and presenting the results in an interactive Tableau dashboard.

**[View the interactive dashboard on Tableau Public](https://public.tableau.com/app/profile/kemfonobong.thompson7446/viz/WhoopRecoveryAnalytics/WhoopDashboard)**

![Dashboard preview](images/dashboard.png)

---

## The question

Whoop gives me a recovery score (0–100) every morning. I wanted to know which of the things it measures actually move that score, and which of them I can control.

## Key findings

Based on **743 days** of data (Oct 2024 – Dec 2026), a linear regression explains **84% of the day-to-day variation** in recovery (R² = 0.84).

| Driver | Effect on recovery (points per 1 SD) | Significant? |
|---|---|---|
| HRV vs. my 7-day baseline | **+14.6** | Yes (p < 0.001) |
| Sleep performance % | +5.8 | Yes (p < 0.001) |
| Time in bed | +3.1 | Yes (p < 0.001) |
| Sleep efficiency % | +1.1 | Yes (p = 0.009) |
| Sleep consistency % | −1.0 | Yes (p = 0.003) |
| Prior-day strain | −0.6 | No (p = 0.055) |
| Resting HR vs. 7-day baseline | −0.1 | No (p = 0.86) |

- **HRV relative to my personal baseline is the dominant driver**, about 2.5× larger than anything else.
- **Sleep is the biggest factor I control.** Getting closer to my full sleep need, and spending enough time in bed to do it, matters far more than how hard I trained the day before.
- **Prior-day strain barely registered.** A hard training day did not reliably lower the next morning's recovery once sleep was accounted for.
- **Recovery dips early in the week.** Monday and Tuesday average about 55, compared with about 61 on Friday.

**Recommendation:** when time is tight, protect sleep before cutting training. A short night costs more recovery than a hard workout.

**Caveat:** Whoop uses HRV as an input to its own recovery score, so part of the model's fit is the algorithm describing itself. The more useful result is the ranking of the behavioural factors beneath HRV.

## Data quality: two bugs I found and fixed

While refreshing the data, the daily table came out with **770 rows for 746 days**. Investigating turned up two silent problems:

1. **Naps were duplicating days.** Whoop logs a nap as a second sleep in the same cycle, so joining sleep to recovery doubled 25 days and sometimes paired a day's recovery with nap stats instead of the overnight sleep. *Fix:* filter to main sleeps (`nap == 0`) before joining.
2. **16 days lost their timestamps.** Times that fell on a round second (e.g. `06:00:00.000Z`) are stored without fractional seconds, and pandas' default date parsing quietly turned them into nulls (`errors="coerce"`). Those days then sorted out of order, which corrupted the rolling 7-day baselines and the prior-day strain feature. *Fix:* parse with `format="ISO8601"`.

After the fixes, the table has exactly one row per day, and the model's R² rose from 0.79 to 0.84.

## How it works

```
Whoop API ──► raw JSON ──► SQLite (clean tables) ──► regression (notebook)
 (OAuth)       raw/          clean/whoop.db         └► CSV exports ──► Tableau dashboard
```

| Step | File | What it does |
|---|---|---|
| 1. Authorise | `src/auth.py` | One-time OAuth 2.0 login; saves access and refresh tokens locally |
| 2. Extract | `src/pull_data.py` | Pulls recovery, sleep, cycle and workout data with pagination and retries |
| 3. Transform | `src/clean_data.py` | Flattens the JSON into tidy tables in `clean/whoop.db` |
| 4. Analyse | `analysis.ipynb` | Feature engineering (7-day HRV/RHR baselines, prior-day strain) and OLS regression with standardised effects |
| 5. Export | `src/export_for_dashboard.py` | Builds a one-row-per-day CSV for Tableau |

**Tools:** Python (pandas, statsmodels, matplotlib), SQLite, REST API with OAuth 2.0, Jupyter, Tableau Public

## Run it yourself

You'll need a Whoop account and a free app from the [Whoop Developer Dashboard](https://developer.whoop.com/).

```bash
git clone https://github.com/kemmyog/whoop-health-analytics.git
cd whoop-health-analytics
pip install -r requirements.txt

cp .env.example .env              # then add your client ID and secret
python src/auth.py                # log in once in your browser
python src/pull_data.py
python src/clean_data.py
python src/export_for_dashboard.py
jupyter lab analysis.ipynb        # run all cells
```

Raw and cleaned data, tokens and `.env` are all gitignored, so no personal health data or credentials are committed.

## What I'd do next

- Model recovery **without HRV**, to isolate the behavioural drivers.
- Validate on a **held-out time period** rather than fitting on all the data.
- Try longer baseline windows (14 or 30 days).
- Add context Whoop doesn't capture, like travel, illness and exam periods, which likely explains much of what's left over.

---

*Built by [Kemmy](https://github.com/kemmyog). I'm a University of Calgary student working toward a career in data analytics.*
