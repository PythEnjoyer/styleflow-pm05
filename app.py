#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Веб-приложение ИС «StyleFlow» (Интернет-магазин одежды) — Модуль 1 (MVP).

Реализованный функционал:
    - Автоматическая инициализация SQLite БД и заполнение тестовыми данными.
    - Регистрация пользователей с серверной валидацией и хэшированием паролей.
    - Авторизация и управление пользовательской сессией (вход / выход).
    - Личный кабинет покупателя: просмотр своих заказов и оформление нового заказа.
    - Панель администратора: просмотр всех заказов клиентов и смена их статусов.
"""

from datetime import date
from functools import wraps
import os
import re
import sqlite3

from flask import (
    Flask,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

# =============================================================================
# КОНФИГУРАЦИЯ ПРИЛОЖЕНИЯ
# =============================================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "styleflow.db")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(
    "STYLEFLOW_SECRET_KEY", "styleflow-pm05-m1-secret-key-2026"
)

# Допустимые значения домена
ALLOWED_SIZES = ("S", "M", "L", "XL")
ALLOWED_PAYMENTS = ("Онлайн", "Карта при получении", "Наличные")

# Регулярные выражения для серверной валидации
LOGIN_REGEX = re.compile(r"^[A-Za-z0-9]{6,}$")
PHONE_REGEX = re.compile(r"^8\(\d{3}\)\d{3}-\d{2}-\d{2}$")
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


# =============================================================================
# РАБОТА С БАЗОЙ ДАННЫХ (SQLite)
# =============================================================================


def get_db() -> sqlite3.Connection:
    """Возвращает соединение с SQLite для текущего HTTP-запроса."""
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(exception=None) -> None:
    """Закрывает соединение с базой данных по завершении запроса."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    """Создает таблицы БД и заполняет их тестовыми данными при первом запуске."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        cur = conn.cursor()

        # Создание структуры таблиц (соответствует sql/schema.sql)
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                login TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT NOT NULL,
                role_id INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (role_id) REFERENCES roles(id)
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                available_sizes TEXT NOT NULL DEFAULT 'S,M,L,XL',
                price REAL NOT NULL,
                description TEXT
            );

            CREATE TABLE IF NOT EXISTS statuses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                status_id INTEGER NOT NULL DEFAULT 1,
                size TEXT NOT NULL,
                delivery_date TEXT NOT NULL,
                payment_method TEXT NOT NULL,
                total_price REAL NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products(id),
                FOREIGN KEY (status_id) REFERENCES statuses(id)
            );
            """
        )

        # Заполнение ролей, если таблица пуста
        if cur.execute("SELECT COUNT(*) FROM roles").fetchone()[0] == 0:
            cur.executemany(
                "INSERT INTO roles (id, code, name) VALUES (?, ?, ?)",
                [
                    (1, "user", "Покупатель"),
                    (2, "admin", "Администратор"),
                ],
            )

        # Заполнение статусов заказа, если таблица пуста
        if cur.execute("SELECT COUNT(*) FROM statuses").fetchone()[0] == 0:
            cur.executemany(
                "INSERT INTO statuses (id, code, name) VALUES (?, ?, ?)",
                [
                    (1, "new", "Новый"),
                    (2, "processing", "В обработке"),
                    (3, "shipped", "Отправлен"),
                    (4, "completed", "Выполнен"),
                ],
            )

        # Заполнение каталога одежды (6 товаров)
        if cur.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            cur.executemany(
                """
                INSERT INTO products (id, name, category, available_sizes, price, description)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        1,
                        "Худи оверсайз «Urban Slate»",
                        "Толстовки и худи",
                        "S,M,L,XL",
                        4590.00,
                        "Плотный хлопок 380 г/м², свободный крой, карман-кенгуру.",
                    ),
                    (
                        2,
                        "Куртка демисезонная «Nord Wind»",
                        "Верхняя одежда",
                        "S,M,L,XL",
                        8990.00,
                        "Ветрозащитная мембрана с водоотталкивающей пропиткой.",
                    ),
                    (
                        3,
                        "Джинсы прямого кроя «Classic Indigo»",
                        "Джинсы и брюки",
                        "S,M,L,XL",
                        5490.00,
                        "Классический деним 100% хлопок, средняя посадка.",
                    ),
                    (
                        4,
                        "Футболка базовая «Pure Cotton»",
                        "Футболки",
                        "S,M,L,XL",
                        1890.00,
                        "Мягкий гребенной хлопок, усиленный воротник.",
                    ),
                    (
                        5,
                        "Свитер вязаный «Nordic Wool»",
                        "Трикотаж",
                        "S,M,L,XL",
                        6290.00,
                        "Смесь мериносовой шерсти и хлопка, комфортная посадка.",
                    ),
                    (
                        6,
                        "Брюки карго «Street Utility»",
                        "Джинсы и брюки",
                        "S,M,L,XL",
                        5190.00,
                        "Износостойкий твил, накладные боковые карманы.",
                    ),
                ],
            )

        # Создание тестовых пользователей (user123 и admin123)
        if cur.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            cur.executemany(
                """
                INSERT INTO users (id, login, password_hash, full_name, phone, email, role_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        1,
                        "user123",
                        generate_password_hash("password123"),
                        "Иванов Алексей Сергеевич",
                        "8(916)555-12-34",
                        "user123@styleflow.ru",
                        1,
                    ),
                    (
                        2,
                        "admin123",
                        generate_password_hash("admin12345"),
                        "Петрова Мария Андреевна",
                        "8(926)777-88-99",
                        "admin@styleflow.ru",
                        2,
                    ),
                ],
            )

        # Создание 3 тестовых заказов для наглядности
        if cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            cur.executemany(
                """
                INSERT INTO orders (
                    user_id, product_id, status_id, size,
                    delivery_date, payment_method, total_price
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (1, 1, 1, "L", "2026-12-10", "Онлайн", 4590.00),
                    (1, 3, 2, "M", "2026-12-12", "Карта при получении", 5490.00),
                    (1, 4, 4, "L", "2026-12-01", "Наличные", 1890.00),
                ],
            )

        conn.commit()
    finally:
        conn.close()


# =============================================================================
# ВСПОМОГАТЕЛЬНЫЕ ДЕКОРАТОРЫ И КОНТЕКСТ ШАБЛОНОВ
# =============================================================================


def login_required(view_func):
    """Ограничивает доступ к маршруту только для авторизованных пользователей."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            flash("Для доступа к этой странице выполните вход в систему.", "error")
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped_view


def admin_required(view_func):
    """Ограничивает доступ к маршруту только для пользователей с ролью admin."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            flash("Необходимо авторизоваться под учетной записью администратора.", "error")
            return redirect(url_for("login"))
        if session.get("role_code") != "admin":
            flash("Доступ запрещен: требуются права администратора.", "error")
            return redirect(url_for("dashboard"))
        return view_func(*args, **kwargs)

    return wrapped_view


@app.context_processor
def inject_current_user():
    """Передает информацию о текущем пользователе во все HTML-шаблоны."""
    return {
        "current_user": {
            "id": session.get("user_id"),
            "login": session.get("login"),
            "full_name": session.get("full_name"),
            "role_code": session.get("role_code"),
        }
        if "user_id" in session
        else None
    }


# =============================================================================
# МАРШРУТЫ ПРИЛОЖЕНИЯ
# =============================================================================


@app.route("/")
def index():
    """Главная страница со списком популярных товаров каталога StyleFlow."""
    db = get_db()
    products = db.execute("SELECT * FROM products ORDER BY id ASC").fetchall()
    return render_template("index.html", products=products)


@app.route("/register", methods=["GET", "POST"])
def register():
    """Страница регистрации нового покупателя с полной серверной валидацией."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    form_data = {
        "login": "",
        "full_name": "",
        "phone": "",
        "email": "",
    }
    errors = []

    if request.method == "POST":
        login_val = request.form.get("login", "").strip()
        password_val = request.form.get("password", "")
        full_name_val = request.form.get("full_name", "").strip()
        phone_val = request.form.get("phone", "").strip()
        email_val = request.form.get("email", "").strip()

        form_data = {
            "login": login_val,
            "full_name": full_name_val,
            "phone": phone_val,
            "email": email_val,
        }

        # Проверка обязательности и форматов полей
        if not LOGIN_REGEX.match(login_val):
            errors.append(
                "Логин должен содержать только латинские буквы и цифры (минимум 6 символов)."
            )
        if len(password_val) < 8:
            errors.append("Пароль должен содержать не менее 8 символов.")
        if len(full_name_val) < 5 or " " not in full_name_val:
            errors.append("Укажите корректное ФИО (минимум имя и фамилию).")
        if not PHONE_REGEX.match(phone_val):
            errors.append("Телефон должен соответствовать формату 8(XXX)XXX-XX-XX.")
        if not EMAIL_REGEX.match(email_val):
            errors.append("Введите корректный адрес электронной почты (Email).")

        db = get_db()
        if not errors:
            existing = db.execute(
                "SELECT id FROM users WHERE LOWER(login) = LOWER(?)", (login_val,)
            ).fetchone()
            if existing is not None:
                errors.append(
                    f"Логин «{login_val}» уже занят. Пожалуйста, выберите другой."
                )

        if not errors:
            try:
                user_role = db.execute(
                    "SELECT id FROM roles WHERE code = 'user'"
                ).fetchone()
                role_id = user_role["id"] if user_role else 1

                db.execute(
                    """
                    INSERT INTO users (login, password_hash, full_name, phone, email, role_id)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        login_val,
                        generate_password_hash(password_val),
                        full_name_val,
                        phone_val,
                        email_val,
                        role_id,
                    ),
                )
                db.commit()
                flash(
                    "Регистрация успешно завершена! Теперь вы можете войти в систему.",
                    "success",
                )
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                errors.append("Пользователь с таким логином уже существует.")
            except sqlite3.Error as exc:
                errors.append(f"Ошибка при сохранении данных в БД: {exc}")

    return render_template("register.html", form_data=form_data, errors=errors)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Страница авторизации пользователя по логину и паролю."""
    if "user_id" in session:
        if session.get("role_code") == "admin":
            return redirect(url_for("admin_panel"))
        return redirect(url_for("dashboard"))

    login_val = ""
    error = None

    if request.method == "POST":
        login_val = request.form.get("login", "").strip()
        password_val = request.form.get("password", "")

        if not login_val or not password_val:
            error = "Заполните оба поля: логин и пароль."
        else:
            db = get_db()
            user = db.execute(
                """
                SELECT u.id, u.login, u.password_hash, u.full_name, r.code AS role_code
                FROM users u
                JOIN roles r ON r.id = u.role_id
                WHERE u.login = ?
                """,
                (login_val,),
            ).fetchone()

            if user is None or not check_password_hash(
                user["password_hash"], password_val
            ):
                error = "Неверный логин или пароль. Проверьте введенные данные."
            else:
                session.clear()
                session["user_id"] = user["id"]
                session["login"] = user["login"]
                session["full_name"] = user["full_name"]
                session["role_code"] = user["role_code"]

                flash(f"Добро пожаловать, {user['full_name']}!", "success")
                if user["role_code"] == "admin":
                    return redirect(url_for("admin_panel"))
                return redirect(url_for("dashboard"))

    return render_template("login.html", login_val=login_val, error=error)


@app.route("/logout")
def logout():
    """Завершение текущей сессии пользователя."""
    session.clear()
    flash("Вы успешно вышли из учетной записи.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard", methods=["GET", "POST"])
@login_required
def dashboard():
    """Рабочая страница покупателя: список своих заказов и создание нового заказа."""
    db = get_db()
    products = db.execute("SELECT * FROM products ORDER BY id ASC").fetchall()
    errors = []

    if request.method == "POST":
        product_id_raw = request.form.get("product_id", "").strip()
        size_val = request.form.get("size", "").strip()
        delivery_date_val = request.form.get("delivery_date", "").strip()
        payment_val = request.form.get("payment_method", "").strip()

        # Валидация параметров заказа
        product = None
        if not product_id_raw.isdigit():
            errors.append("Выберите корректный товар из каталога.")
        else:
            product = db.execute(
                "SELECT id, price FROM products WHERE id = ?", (int(product_id_raw),)
            ).fetchone()
            if product is None:
                errors.append("Выбранный товар не найден в каталоге.")

        if size_val not in ALLOWED_SIZES:
            errors.append("Выберите допустимый размер одежды (S, M, L или XL).")

        if not delivery_date_val:
            errors.append("Укажите желаемую дату доставки.")
        else:
            try:
                date.fromisoformat(delivery_date_val)
            except ValueError:
                errors.append("Некорректный формат даты доставки.")

        if payment_val not in ALLOWED_PAYMENTS:
            errors.append("Выберите корректный способ оплаты.")

        if not errors and product is not None:
            try:
                new_status = db.execute(
                    "SELECT id FROM statuses WHERE code = 'new'"
                ).fetchone()
                status_id = new_status["id"] if new_status else 1

                db.execute(
                    """
                    INSERT INTO orders (
                        user_id, product_id, status_id, size,
                        delivery_date, payment_method, total_price
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session["user_id"],
                        product["id"],
                        status_id,
                        size_val,
                        delivery_date_val,
                        payment_val,
                        product["price"],
                    ),
                )
                db.commit()
                flash("Заказ успешно оформлен и получил статус «Новый»!", "success")
                return redirect(url_for("dashboard"))
            except sqlite3.Error as exc:
                errors.append(f"Не удалось создать заказ: {exc}")

    # Получение списка заказов текущего пользователя
    my_orders = db.execute(
        """
        SELECT
            o.id,
            p.name AS product_name,
            o.size,
            o.delivery_date,
            o.payment_method,
            o.total_price,
            o.created_at,
            s.code AS status_code,
            s.name AS status_name
        FROM orders o
        JOIN products p ON p.id = o.product_id
        JOIN statuses s ON s.id = o.status_id
        WHERE o.user_id = ?
        ORDER BY o.id DESC
        """,
        (session["user_id"],),
    ).fetchall()

    return render_template(
        "dashboard.html",
        products=products,
        orders=my_orders,
        sizes=ALLOWED_SIZES,
        payments=ALLOWED_PAYMENTS,
        errors=errors,
        today_iso=date.today().isoformat(),
    )


@app.route("/admin")
@admin_required
def admin_panel():
    """Панель администратора: просмотр всех заказов и управление их статусами."""
    db = get_db()
    statuses = db.execute("SELECT * FROM statuses ORDER BY id ASC").fetchall()
    all_orders = db.execute(
        """
        SELECT
            o.id,
            u.full_name AS client_name,
            u.phone AS client_phone,
            u.login AS client_login,
            p.name AS product_name,
            o.size,
            o.delivery_date,
            o.payment_method,
            o.total_price,
            o.created_at,
            o.status_id,
            s.code AS status_code,
            s.name AS status_name
        FROM orders o
        JOIN users u ON u.id = o.user_id
        JOIN products p ON p.id = o.product_id
        JOIN statuses s ON s.id = o.status_id
        ORDER BY o.id DESC
        """
    ).fetchall()

    return render_template(
        "admin.html",
        orders=all_orders,
        statuses=statuses,
    )


@app.route("/admin/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def admin_update_status(order_id: int):
    """Обновление статуса выбранного заказа администратором."""
    status_id_raw = request.form.get("status_id", "").strip()
    if not status_id_raw.isdigit():
        flash("Указан некорректный статус заказа.", "error")
        return redirect(url_for("admin_panel"))

    db = get_db()
    status_row = db.execute(
        "SELECT id, name FROM statuses WHERE id = ?", (int(status_id_raw),)
    ).fetchone()
    order_row = db.execute(
        "SELECT id FROM orders WHERE id = ?", (order_id,)
    ).fetchone()

    if status_row is None or order_row is None:
        flash("Заказ или статус не найден в базе данных.", "error")
        return redirect(url_for("admin_panel"))

    try:
        db.execute(
            "UPDATE orders SET status_id = ? WHERE id = ?",
            (status_row["id"], order_id),
        )
        db.commit()
        flash(
            f"Статус заказа #{order_id} успешно изменен на «{status_row['name']}».",
            "success",
        )
    except sqlite3.Error as exc:
        flash(f"Ошибка при обновлении статуса: {exc}", "error")

    return redirect(url_for("admin_panel"))


# Инициализация БД при запуске приложения
init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
