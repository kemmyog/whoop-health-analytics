"""
Exports data from clean/whoop.db into CSV files that Tableau Public can
read directly (Tableau Public only supports flat files, not database
connections like SQLite).

Produces:
- clean/daily_analysis.csv: one row per day, already joined and with the
  same engineered features used in the regression (prior-day strain,
  HRV/RHR deviation from baseline). This is the main file to connect
  Tableau to.
- clean/recovery.csv, clean/sleep.csv, clean/cycle.csv, clean/workout.csv:
  the raw cleaned tables, in case you want to build additional views
  (e.g. a workout-type breakdown) that need fields not in the daily table.
"""

import sqlite3
import pandas as pd

CLEAN_DB = "clean/whoop.db"

# Timestamps come in mixed precision (with/without fractional seconds), so
# tell pandas to accept any ISO 8601 form instead of guessing one format.
ISO = {"format": "ISO8601", "utc": True}


def main():
    conn = sqlite3.connect(CLEAN_DB)
    recovery = pd.read_sql("SELECT * FROM recovery", conn, parse_dates={"created_at": ISO})
    sleep = pd.read_sql("SELECT * FROM sleep", conn, parse_dates={"start": ISO, "end": ISO})
    cycle = pd.read_sql("SELECT * FROM cycle", conn, parse_dates={"start": ISO, "end": ISO})
    workout = pd.read_sql("SELECT * FROM workout", conn, parse_dates={"start": ISO, "end": ISO})
    conn.close()

    # Same join + feature engineering as the analysis notebook.
    # Keep only main overnight sleeps. Naps share a cycle_id with the main
    # sleep, so joining them in would create duplicate days.
    sleep = sleep[sleep["nap"] == 0]
    df = recovery.merge(cycle, on="cycle_id", suffixes=("", "_cycle"))
    df = df.merge(sleep, on="cycle_id", how="left", suffixes=("", "_sleep"))
    df = df.sort_values("start").reset_index(drop=True)

    df["prior_day_strain"] = df["strain"].shift(1)
    df["rhr_7d_baseline"] = df["resting_heart_rate"].rolling(7, min_periods=3).mean().shift(1)
    df["hrv_7d_baseline"] = df["hrv_rmssd_milli"].rolling(7, min_periods=3).mean().shift(1)
    df["rhr_deviation"] = df["resting_heart_rate"] - df["rhr_7d_baseline"]
    df["hrv_deviation"] = df["hrv_rmssd_milli"] - df["hrv_7d_baseline"]

    # A couple of extra fields that are handy for a dashboard specifically
    # (not needed for the regression, but nice to filter/group by).
    df["date"] = df["start"].dt.date
    df["day_of_week"] = df["start"].dt.day_name()
    df["month"] = df["start"].dt.strftime("%Y-%m")

    dashboard_cols = [
        "date", "day_of_week", "month", "recovery_score", "strain",
        "sleep_performance_pct", "sleep_consistency_pct", "sleep_efficiency_pct",
        "time_in_bed_min", "light_sleep_min", "deep_sleep_min", "rem_sleep_min",
        "prior_day_strain", "resting_heart_rate", "hrv_rmssd_milli",
        "rhr_deviation", "hrv_deviation",
    ]
    daily = df[dashboard_cols]
    daily.to_csv("clean/daily_analysis.csv", index=False)
    print(f"Wrote clean/daily_analysis.csv ({len(daily)} rows)")

    recovery.to_csv("clean/recovery.csv", index=False)
    sleep.to_csv("clean/sleep.csv", index=False)
    cycle.to_csv("clean/cycle.csv", index=False)
    workout.to_csv("clean/workout.csv", index=False)
    print("Wrote raw table CSVs: recovery.csv, sleep.csv, cycle.csv, workout.csv")


if __name__ == "__main__":
    main()
