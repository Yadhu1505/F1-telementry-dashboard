import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import requests

BASE = "https://api.openf1.org/v1"
CACHE = Path(__file__).parent / "cache"
CACHE.mkdir(exist_ok=True)

DRIVER = "VER"            # change to LEC, NOR, HAM... to compare
FUEL_PER_LAP = 0.03       # ASSUMPTION: seconds gained per lap as fuel burns off


def get(endpoint, **params):
    name = endpoint + "_" + "_".join(f"{k}-{v}" for k, v in sorted(params.items())) + ".json"
    file = CACHE / name
    if file.exists():
        return json.loads(file.read_text())
    response = requests.get(f"{BASE}/{endpoint}", params=params, timeout=60)
    response.raise_for_status()
    data = response.json()
    file.write_text(json.dumps(data))
    time.sleep(0.5)
    return data


session = get("sessions", year=2024, country_name="Bahrain", session_name="Race")[0]
key = session["session_key"]

drivers = pd.DataFrame(get("drivers", session_key=key)).drop_duplicates("driver_number")
laps = pd.DataFrame(get("laps", session_key=key))
stints = pd.DataFrame(get("stints", session_key=key))
pits = pd.DataFrame(get("pit", session_key=key))

# --- attach compound and tyre age to every lap ---
laps["compound"] = None
laps["tyre_age"] = np.nan
laps["stint"] = np.nan
for _, s in stints.iterrows():
    end = 999 if pd.isna(s["lap_end"]) else s["lap_end"]
    mask = (
        (laps["driver_number"] == s["driver_number"])
        & (laps["lap_number"] >= s["lap_start"])
        & (laps["lap_number"] <= end)
    )
    laps.loc[mask, "compound"] = s["compound"]
    laps.loc[mask, "tyre_age"] = s["tyre_age_at_start"] + (laps.loc[mask, "lap_number"] - s["lap_start"])
    laps.loc[mask, "stint"] = s["stint_number"]

laps = laps.merge(drivers[["driver_number", "name_acronym"]], on="driver_number")
total_laps = laps["lap_number"].max()

# --- clean laps: remove lap 1, pit laps, missing times, slow outliers ---
clean = laps.dropna(subset=["lap_duration", "compound"]).copy()
clean = clean[clean["lap_number"] > 1]
if "is_pit_out_lap" in clean.columns:
    clean = clean[clean["is_pit_out_lap"] != True]
if not pits.empty:
    pit_keys = set(zip(pits["driver_number"], pits["lap_number"]))
    clean = clean[[(d, l) not in pit_keys for d, l in zip(clean["driver_number"], clean["lap_number"])]]
median = clean.groupby("driver_number")["lap_duration"].transform("median")
clean = clean[clean["lap_duration"] < 1.07 * median]

# --- fuel correction: take out the time gained as the car gets lighter ---
clean["fuel_corrected"] = clean["lap_duration"] - FUEL_PER_LAP * (total_laps - clean["lap_number"])

mine = clean[clean["name_acronym"] == DRIVER].copy()
colours = {"SOFT": "#d62728", "MEDIUM": "#e0b000", "HARD": "#555555"}

# --- tyre wear: slope of fuel-corrected time against tyre age, per stint ---
print(f"\nTyre degradation for {DRIVER} (seconds per lap of tyre age):")
for stint_no, g in mine.groupby("stint"):
    if len(g) >= 5:
        slope = np.polyfit(g["tyre_age"], g["fuel_corrected"], 1)[0]
        print(f"  stint {int(stint_no)} {g['compound'].iloc[0]:<6} {len(g)} laps  {slope:+.3f} s/lap")

fig1 = px.scatter(
    mine, x="lap_number", y="lap_duration", color="compound",
    color_discrete_map=colours, title=f"{DRIVER} lap times, Bahrain 2024",
    labels={"lap_number": "Lap", "lap_duration": "Lap time (s)"},
)
fig2 = px.scatter(
    mine, x="tyre_age", y="fuel_corrected", color="compound", symbol="stint",
    color_discrete_map=colours, trendline="ols" if False else None,
    title=f"{DRIVER} fuel-corrected lap time vs tyre age",
    labels={"tyre_age": "Tyre age (laps)", "fuel_corrected": "Fuel-corrected lap time (s)"},
)
fig1.show()
fig2.show()
