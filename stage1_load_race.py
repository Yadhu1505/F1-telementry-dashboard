import json
import time
from pathlib import Path

import pandas as pd
import requests

BASE = "https://api.openf1.org/v1"
cache_dir = Path(__file__).parent / "cache"
cache_dir.mkdir(exist_ok=True)


def get(endpoint, **params):
    """Download data from OpenF1 once, then reuse the saved copy."""
    name = endpoint + "_" + "_".join(f"{k}-{v}" for k, v in sorted(params.items())) + ".json"
    path = cache_dir / name
    if path.exists():
        return json.loads(path.read_text())
    time.sleep(0.5)  # be polite to the free server
    response = requests.get(f"{BASE}/{endpoint}", params=params, timeout=60)
    response.raise_for_status()
    data = response.json()
    path.write_text(json.dumps(data))
    return data


# 1. find the 2024 Bahrain Grand Prix race session
sessions = get("sessions", year=2024, country_name="Bahrain", session_name="Race")
session_key = sessions[0]["session_key"]
print("Session key:", session_key)

# 2. drivers, laps and tyre stints
drivers = pd.DataFrame(get("drivers", session_key=session_key))
laps = pd.DataFrame(get("laps", session_key=session_key))
stints = pd.DataFrame(get("stints", session_key=session_key))

# 3. work out the tyre compound and tyre age for each lap
laps["compound"] = None
laps["tyre_age"] = None
for _, s in stints.iterrows():
    lap_end = s["lap_end"] if pd.notna(s["lap_end"]) else 999
    mask = (laps["driver_number"] == s["driver_number"]) & laps["lap_number"].between(s["lap_start"], lap_end)
    laps.loc[mask, "compound"] = s["compound"]
    laps.loc[mask, "tyre_age"] = s["tyre_age_at_start"] + (laps.loc[mask, "lap_number"] - s["lap_start"])

# 4. add the driver code and print the first laps
laps = laps.merge(drivers[["driver_number", "name_acronym"]], on="driver_number", how="left")
print(laps[["name_acronym", "lap_number", "lap_duration", "compound", "tyre_age"]].head(10))
