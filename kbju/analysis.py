import base64
from io import BytesIO

import pandas as pd
from matplotlib.figure import Figure

COLS = ["kcal", "protein", "fat", "carbs"]


def week_table(entries, workouts, norm_kcal, end):
    days = pd.date_range(end=end, periods=7).date

    food = pd.DataFrame([[e.date] + [getattr(e, c) for c in COLS] for e in entries],
                        columns=["date"] + COLS)
    table = food.groupby("date").sum().reindex(index=days, columns=COLS).astype(float)

    extra = pd.DataFrame([[w.date, w.kcal] for w in workouts if not w.included],
                         columns=["date", "kcal"])
    extra = extra.groupby("date")["kcal"].sum().reindex(days).astype(float).fillna(0)

    table["spent"] = norm_kcal + extra
    table["diff"] = table["kcal"] - table["spent"]
    table["logged"] = table["kcal"].notna()  # есть ли записи о еде
    table["date"] = days
    return table


def week_chart(table):
    labels = [d.strftime("%d.%m") for d in table["date"]]
    fig = Figure(figsize=(8, 4.5))
    ax = fig.subplots()
    ax.bar(labels, table["kcal"].fillna(0), color="#7fbf97", label="Потребление")
    ax.plot(labels, table["spent"], color="#b3403a", marker="o", label="Траты")
    ax.set_ylabel("ккал")
    ax.set_ylim(bottom=0)
    ax.legend()
    fig.tight_layout()

    buffer = BytesIO()
    fig.savefig(buffer, format="png")
    return base64.b64encode(buffer.getvalue()).decode()