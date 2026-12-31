"""
Cleans raw WHOOP JSON (from raw/) into tidy tables loaded into a SQLite
database at clean/whoop.db.

This is the "silver layer" of the pipeline. It:
1. Finds the most recent raw JSON file for each collection (recovery,
   sleep, cycle, workout).
2. Flattens each record's nested "score" fields into flat columns.
3. Converts timestamp strings and millisecond durations into more
   usable types (datetime, minutes).
4. Loads each collection into its own table in clean/whoop.db,
   replacing old data each run so re-running is always safe.

Your analysis notebook should read from clean/whoop.db, not from raw/.
"""

import glob
import json
import os
import sqlite3

import pandas as pd

RAW_DIR = "raw"
CLEAN_DB = os.path.join("clean", "whoop.db")


def latest_raw_file(collection: str) -> str:
    pattern = os.path.join(RAW_DIR, f"{collection}_*.json")
    matches = sorted(glob.glob(pattern))
    if not matches:
        raise FileNotFoundError(
            f"No raw file found for '{collection}'. Run src/pull_data.py first."
        )
    return matches[-1]  # timestamps sort lexically, so last = most recent


def load_raw(collection: str) -> list:
    path = latest_raw_file(collection)
    with open(path) as f:
        records = json.load(f)
    print(f"Loaded {len(records)} raw '{collection}' records from {path}")
    return records


def ms_to_minutes(ms):
    if ms is None:
        return None
    return round(ms / 60000, 2)


def clean_recovery(records: list) -> pd.DataFrame:
    rows = []
    for r in records:
        score = r.get("score") or {}
        rows.append(
            {
                "cycle_id": r.get("cycle_id"),
                "sleep_id": r.get("sleep_id"),
                "created_at": r.get("created_at"),
                "score_state": r.get("score_state"),
                "recovery_score": score.get("recovery_score"),
                "resting_heart_rate": score.get("resting_heart_rate"),
                "hrv_rmssd_milli": score.get("hrv_rmssd_milli"),
                "spo2_percentage": score.get("spo2_percentage"),
                "skin_temp_celsius": score.get("skin_temp_celsius"),
            }
        )
    df = pd.DataFrame(rows)
    if not df.empty:
        df["created_at"] = pd.to_datetime(df["created_at"], format="ISO8601", utc=True, errors="coerce")
    return df


def clean_sleep(records: list) -> pd.DataFrame:
    rows = []
    for r in records:
        score = r.get("score") or {}
        stage = score.get("stage_summary") or {}
        rows.append(
            {
                "sleep_id": r.get("id"),
                "cycle_id": r.get("cycle_id"),
                "start": r.get("start"),
                "end": r.get("end"),
                "nap": r.get("nap"),
                "score_state": r.get("score_state"),
                "sleep_performance_pct": score.get("sleep_performance_percentage"),
                "sleep_consistency_pct": score.get("sleep_consistency_percentage"),
                "sleep_efficiency_pct": score.get("sleep_efficiency_percentage"),
                "respiratory_rate": score.get("respiratory_rate"),
                "time_in_bed_min": ms_to_minutes(stage.get("total_in_bed_time_milli")),
                "time_awake_min": ms_to_minutes(stage.get("total_awake_time_milli")),
                "light_sleep_min": ms_to_minutes(stage.get("total_light_sleep_time_milli")),
                "deep_sleep_min": ms_to_minutes(stage.get("total_slow_wave_sleep_time_milli")),
                "rem_sleep_min": ms_to_minutes(stage.get("total_rem_sleep_time_milli")),
                "disturbance_count": stage.get("disturbance_count"),
            }
        )
    df = pd.DataFrame(rows)
    if not df.empty:
        df["start"] = pd.to_datetime(df["start"], format="ISO8601", utc=True, errors="coerce")
        df["end"] = pd.to_datetime(df["end"], format="ISO8601", utc=True, errors="coerce")
    return df


def clean_cycle(records: list) -> pd.DataFrame:
    rows = []
    for r in records:
        score = r.get("score") or {}
        rows.append(
            {
                "cycle_id": r.get("id"),
                "start": r.get("start"),
                "end": r.get("end"),
                "score_state": r.get("score_state"),
                "strain": score.get("strain"),
                "kilojoule": score.get("kilojoule"),
                "average_heart_rate": score.get("average_heart_rate"),
                "max_heart_rate": score.get("max_heart_rate"),
            }
        )
    df = pd.DataFrame(rows)
    if not df.empty:
        df["start"] = pd.to_datetime(df["start"], format="ISO8601", utc=True, errors="coerce")
        df["end"] = pd.to_datetime(df["end"], format="ISO8601", utc=True, errors="coerce")
    return df


def clean_workout(records: list) -> pd.DataFrame:
    rows = []
    for r in records:
        score = r.get("score") or {}
        rows.append(
            {
                "workout_id": r.get("id"),
                "sport_name": r.get("sport_name"),
                "start": r.get("start"),
                "end": r.get("end"),
                "score_state": r.get("score_state"),
                "strain": score.get("strain"),
                "average_heart_rate": score.get("average_heart_rate"),
                "max_heart_rate": score.get("max_heart_rate"),
                "kilojoule": score.get("kilojoule"),
                "distance_meter": score.get("distance_meter"),
            }
        )
    df = pd.DataFrame(rows)
    if not df.empty:
        df["start"] = pd.to_datetime(df["start"], format="ISO8601", utc=True, errors="coerce")
        df["end"] = pd.to_datetime(df["end"], format="ISO8601", utc=True, errors="coerce")
    return df


CLEANERS = {
    "recovery": clean_recovery,
    "sleep": clean_sleep,
    "cycle": clean_cycle,
    "workout": clean_workout,
}


def main():
    os.makedirs("clean", exist_ok=True)
    conn = sqlite3.connect(CLEAN_DB)

    for collection, cleaner in CLEANERS.items():
        raw_records = load_raw(collection)
        df = cleaner(raw_records)

        # if_exists="replace" so re-running this script is always safe
        # and never duplicates rows.
        df.to_sql(collection, conn, if_exists="replace", index=False)
        print(f"  -> wrote {len(df)} rows to table '{collection}'\n")

    conn.close()
    print(f"Done. Clean data is in {CLEAN_DB}")


if __name__ == "__main__":
    main()
