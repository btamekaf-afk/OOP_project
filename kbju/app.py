import os
from functools import wraps

from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from calc import ACTIVITY, calc_norm
from datetime import date

import requests
from models import FoodEntry, Product, Profile, User, Workout, db, Imported
from off import search_off

from datetime import timedelta
from analysis import week_chart, week_table

import re
from intervals import get_workouts

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-key")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///kbju.db"
db.init_app(app)

with app.app_context():
    db.create_all()


@app.before_request
def load_user():
    user_id = session.get("user_id")
    g.user = db.session.get(User, user_id) if user_id else None


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


@app.route("/")
@login_required
def index():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]

        if not username or len(password) < 6:
            flash("Введите логин и пароль не короче 6 символов")
        elif User.query.filter_by(username=username).first():
            flash("Такой логин уже занят")
        else:
            user = User(username=username,
                        password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            session["user_id"] = user.id
            return redirect(url_for("index"))

    return render_template("auth.html", title="Регистрация")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(username=request.form["username"].strip()).first()

        if user and check_password_hash(user.password_hash, request.form["password"]):
            session.clear()
            session["user_id"] = user.id
            return redirect(url_for("index"))
        flash("Неверный логин или пароль")

    return render_template("auth.html", title="Вход")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    p = Profile.query.filter_by(user_id=g.user.id).first()

    if request.method == "POST":
        try:
            sex = request.form["sex"]
            activity = request.form["activity"]
            age = int(request.form["age"])
            height = float(request.form["height"])
            weight = float(request.form["weight"])
            body_fat = request.form.get("body_fat")
            body_fat = float(body_fat) if body_fat else None
            valid = (sex in ("m", "f") and activity in ACTIVITY
                     and 18 <= age <= 100 and 100 <= height <= 250
                     and 30 <= weight <= 300)
            valid = valid and (body_fat is None or 3 <= body_fat <= 60)
        except ValueError:
            valid = False

        if valid:
            if p is None:
                p = Profile(user_id=g.user.id)
                db.session.add(p)
            p.sex, p.activity = sex, activity
            p.age, p.height, p.weight = age, height, weight
            p.body_fat = body_fat
            db.session.commit()
            return redirect(url_for("profile"))
        flash("Проверьте введённые данные")

    norm = calc_norm(p) if p else None
    return render_template("profile.html", p=p, norm=norm, levels=ACTIVITY)

def read_food(form):
    """Читает название и КБЖУ на 100 г, при ошибке даёт ValueError."""
    data = {"name": form["name"].strip()[:200]}
    for key in ("kcal", "protein", "fat", "carbs"):
        data[key] = float(form[key].replace(",", "."))
        limit = 900 if key == "kcal" else 100
        if not 0 <= data[key] <= limit:
            raise ValueError
    if not data["name"]:
        raise ValueError
    return data


def get_day(text):
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return date.today()





@app.route("/diary")
@login_required
def diary():
    day = get_day(request.args.get("date"))
    mode = request.args.get("mode", "search")
    q = request.args.get("q", "").strip()
    own, found = [], []
    if q:
        own = [p for p in Product.query.filter_by(user_id=g.user.id)
               if q.lower() in p.name.lower()]
        try:
            found = search_off(q)
        except (requests.RequestException, ValueError):
            flash("Open Food Facts не отвечает. Попробуйте позже или введите вручную")

    entries = FoodEntry.query.filter_by(user_id=g.user.id, date=day).all()
    total = {k: sum(getattr(e, k) for e in entries)
             for k in ("kcal", "protein", "fat", "carbs")}
    extra = Workout.query.filter_by(user_id=g.user.id, date=day, included=False).all()
    extra_kcal = sum(w.kcal for w in extra)
    p = Profile.query.filter_by(user_id=g.user.id).first()
    norm = calc_norm(p) if p else None
    goal = norm["kcal"] + round(extra_kcal) if norm else 0
    diff = goal - round(total["kcal"])
    return render_template("diary.html", day=day, mode=mode, q=q, own=own,
                           found=found, entries=entries, total=total,
                           offer=session.get("offer"), extra=extra,
                           extra_kcal=extra_kcal, norm=norm, goal=goal, diff=diff)


@app.route("/diary/add", methods=["POST"])
@login_required
def add_entry():
    day = get_day(request.form.get("date"))
    mode = request.form.get("mode", "search")
    try:
        food = read_food(request.form)
        grams = float(request.form["grams"])
        if not 0 < grams <= 5000:
            raise ValueError
    except ValueError:
        flash("Проверьте вес и КБЖУ")
    else:
        if mode == "manual":
            session["offer"] = food.copy()  # значения на 100 г
        for key in ("kcal", "protein", "fat", "carbs"):
            food[key] = food[key] * grams / 100
        db.session.add(FoodEntry(user_id=g.user.id, date=day, grams=grams, **food))
        db.session.commit()
    return redirect(url_for("diary", date=day, mode=mode))


@app.route("/diary/save", methods=["POST"])
@login_required
def save_offer():
    offer = session.pop("offer", None)
    if offer and request.form["answer"] == "yes":
        db.session.add(Product(user_id=g.user.id, **offer))
        db.session.commit()
        flash("Продукт сохранён")
    day = get_day(request.form.get("date"))
    return redirect(url_for("diary", date=day, mode="manual"))

@app.route("/diary/delete/<int:entry_id>", methods=["POST"])
@login_required
def delete_entry(entry_id):
    entry = FoodEntry.query.filter_by(id=entry_id, user_id=g.user.id).first_or_404()
    day = entry.date
    db.session.delete(entry)
    db.session.commit()
    return redirect(url_for("diary", date=day))


@app.route("/products", methods=["GET", "POST"])
@app.route("/products/<int:product_id>", methods=["GET", "POST"])
@login_required
def products(product_id=None):
    product = None
    if product_id:
        product = Product.query.filter_by(id=product_id, user_id=g.user.id).first_or_404()

    if request.method == "POST":
        try:
            data = read_food(request.form)
        except ValueError:
            flash("Проверьте название и КБЖУ")
        else:
            if product is None:
                product = Product(user_id=g.user.id)
                db.session.add(product)
            for key, value in data.items():
                setattr(product, key, value)
            db.session.commit()
            return redirect(url_for("products"))

    q = request.args.get("q", "").strip()
    sort = request.args.get("sort", "new")
    show_all = "all" in request.args

    items = (Product.query.filter_by(user_id=g.user.id)
             .order_by(Product.id.desc()).all())
    if q:
        items = [p for p in items if q.lower() in p.name.lower()]
    elif not show_all:
        items = items[:5]

    if sort == "name":
        items.sort(key=lambda p: p.name.lower())
    elif sort == "kcal":
        items.sort(key=lambda p: p.kcal)
    elif sort == "protein":
        items.sort(key=lambda p: p.protein, reverse=True)

    return render_template("products.html", items=items, product=product,
                           q=q, sort=sort, show_all=show_all)


@app.route("/products/delete/<int:product_id>", methods=["POST"])
@login_required
def delete_product(product_id):
    product = Product.query.filter_by(id=product_id, user_id=g.user.id).first_or_404()
    db.session.delete(product)
    db.session.commit()
    return redirect(url_for("products"))

@app.route("/activity", methods=["GET", "POST"])
@login_required
def activity():
    day = get_day(request.values.get("date"))

    if request.method == "POST":
        name = request.form["name"].strip()[:100]
        try:
            kcal = float(request.form["kcal"].replace(",", "."))
        except ValueError:
            kcal = 0
        if name and 0 < kcal <= 5000:
            db.session.add(Workout(user_id=g.user.id, date=day, name=name, kcal=kcal,
                                   included="included" in request.form))
            db.session.commit()
            return redirect(url_for("activity", date=day))
        flash("Проверьте название и калории")

    items = Workout.query.filter_by(user_id=g.user.id, date=day).all()
    p = Profile.query.filter_by(user_id=g.user.id).first()
    return render_template("activity.html", day=day, items=items,
                           total=sum(w.kcal for w in items),
                           usually_included=p is not None and p.activity != "min")


@app.route("/activity/delete/<int:workout_id>", methods=["POST"])
@login_required
def delete_workout(workout_id):
    workout = Workout.query.filter_by(id=workout_id, user_id=g.user.id).first_or_404()
    day = workout.date
    db.session.delete(workout)
    db.session.commit()
    return redirect(url_for("activity", date=day))


@app.route("/analysis")
@login_required
def analysis():
    p = Profile.query.filter_by(user_id=g.user.id).first()
    if p is None:
        flash("Сначала заполните профиль")
        return redirect(url_for("profile"))

    end = get_day(request.args.get("date"))
    start = end - timedelta(days=6)
    entries = FoodEntry.query.filter(FoodEntry.user_id == g.user.id,
                                     FoodEntry.date.between(start, end)).all()
    workouts = Workout.query.filter(Workout.user_id == g.user.id,
                                    Workout.date.between(start, end)).all()

    table = week_table(entries, workouts, calc_norm(p)["kcal"], end)
    logged = table[table["logged"]]
    avg = None
    if len(logged):
        avg = logged[["kcal", "spent", "diff", "protein", "fat", "carbs"]].mean().round().to_dict()

    return render_template("analysis.html", end=end, rows=table.to_dict("records"),
                           avg=avg, count=len(logged), chart=week_chart(table))

@app.route("/intervals/import", methods=["POST"])
@login_required
def intervals_import():
    athlete_id = request.form["athlete_id"].strip()
    api_key = request.form["api_key"].strip()
    if not re.fullmatch(r"i?\d+", athlete_id) or not api_key:
        flash("Проверьте Athlete ID и API Key")
        return redirect(url_for("activity"))
    try:
        workouts = get_workouts(athlete_id, api_key)
    except (requests.RequestException, KeyError, ValueError):
        flash("Не удалось получить данные. Проверьте ID и ключ")
        return redirect(url_for("activity"))

    added = 0
    for w in workouts:
        activity_id = w.pop("activity_id")
        if not Imported.query.filter_by(user_id=g.user.id, activity_id=activity_id).first():
            db.session.add(Imported(user_id=g.user.id, activity_id=activity_id))
            db.session.add(Workout(user_id=g.user.id,
                                   included="included" in request.form, **w))
            added += 1
    db.session.commit()
    flash(f"Загружено новых тренировок: {added}")
    return redirect(url_for("activity"))


if __name__ == "__main__":
    app.run(debug=True)