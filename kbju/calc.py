# ключ: (описание, коэффициент)
ACTIVITY = {
    "min": ("Сидячий образ жизни, без тренировок", 1.2),
    "light": ("Тренировки 1–3 раза в неделю", 1.375),
    "medium": ("Тренировки 3–5 раз в неделю", 1.55),
    "high": ("Тренировки 6–7 раз в неделю", 1.725),
    "extreme": ("Тяжёлый физический труд и тренировки", 1.9),
}


def calc_norm(p):
    if p.body_fat:
        lean = p.weight * (1 - p.body_fat / 100)  # масса без жира
        bmr = 370 + 21.6 * lean
    else:
        bmr = 10 * p.weight + 6.25 * p.height - 5 * p.age
        bmr += 5 if p.sex == "m" else -161

    kcal = bmr * ACTIVITY[p.activity][1]
    protein = 2 * lean if p.body_fat else kcal * 0.2 / 4
    fat = kcal * 0.3 / 9
    carbs = (kcal - protein * 4 - fat * 9) / 4  # остаток калорий
    return {
        "bmr": round(bmr),
        "kcal": round(kcal),
        "protein": round(protein),
        "fat": round(fat),
        "carbs": round(carbs),
    }