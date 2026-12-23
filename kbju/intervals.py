from datetime import date, timedelta

import requests


def get_workouts(athlete_id, api_key):
    url = f"https://intervals.icu/api/v1/athlete/{athlete_id}/activities"
    params = {"oldest": str(date.today() - timedelta(days=6)),
              "newest": f"{date.today()}T23:59:59"}
    r = requests.get(url, params=params, auth=("API_KEY", api_key), timeout=10)
    r.raise_for_status()

    return [{"activity_id": str(a["id"]),
             "date": date.fromisoformat(a["start_date_local"][:10]),
             "name": (a.get("name") or a.get("type") or "Тренировка")[:100],
             "kcal": a["calories"]}
            for a in r.json() if a.get("calories")]