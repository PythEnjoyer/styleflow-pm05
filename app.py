#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Веб-приложение ИС «StyleFlow» (Интернет-магазин одежды) — Модуль 3 (Финал).

Реализованный функционал:
    - Реляционная БД SQLite с таблицей аудита `request_log`, индексами и CHECK.
    - Регистрация, авторизация, личный кабинет покупателя и панель администратора.
    - Автоматическое журналирование создания заказов и каждой смены статуса.
    - REST API:
        * GET  /api/check-login
        * GET  /api/orders (?status=...&from=...&to=...)
        * POST /api/orders
        * GET  /api/orders/<id>/history
    - HTTP-кэширование статических ресурсов (Cache-Control) для оптимизации Lighthouse.
"""

from datetime import date
from functools import wraps
import math
import os
import re
import sqlite3

from flask import (
    Flask,
    flash,
    g,
    jsonify,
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
    "STYLEFLOW_SECRET_KEY", "styleflow-pm05-m3-secret-key-2026"
)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 604800  # 7 дней для статики

ALLOWED_SIZES = ("S", "M", "L", "XL")
ALLOWED_PAYMENTS = ("Онлайн", "Карта при получении", "Наличные")
ADMIN_PER_PAGE = 5

LOGIN_REGEX = re.compile(r"^[A-Za-z0-9]{6,}$")
PHONE_REGEX = re.compile(r"^8\(\d{3}\)\d{3}-\d{2}-\d{2}$")
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


# =============================================================================
# ОПТИМИЗАЦИЯ HTTP-ЗАГОЛОВКОВ (Cache-Control И БЕЗОПАСНОСТЬ)
# =============================================================================


@app.after_request
def add_performance_and_security_headers(response):
    """Добавляет заголовки кэширования для статики и базовые заголовки безопасности."""
    if request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "public, max-age=604800, immutable"
    else:
        response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return response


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
    """Создает таблицы, индексы, таблицу request_log и заполняет недостающие демо-данные."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        cur = conn.cursor()

        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                login TEXT NOT NULL UNIQUE CHECK(length(login) >= 6),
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
                price REAL NOT NULL CHECK(price > 0),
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
                size TEXT NOT NULL CHECK(size IN ('S', 'M', 'L', 'XL')),
                delivery_date TEXT NOT NULL,
                payment_method TEXT NOT NULL CHECK(
                    payment_method IN ('Онлайн', 'Карта при получении', 'Наличные')
                ),
                total_price REAL NOT NULL CHECK(total_price > 0),
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products(id),
                FOREIGN KEY (status_id) REFERENCES statuses(id)
            );

            CREATE TABLE IF NOT EXISTS request_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                old_status_id INTEGER NULL,
                new_status_id INTEGER NOT NULL,
                changed_by INTEGER NOT NULL,
                changed_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
                FOREIGN KEY (old_status_id) REFERENCES statuses(id),
                FOREIGN KEY (new_status_id) REFERENCES statuses(id),
                FOREIGN KEY (changed_by) REFERENCES users(id)
            );

            -- Индексы Модуля 3 для ускорения поиска, фильтрации и аудита
            CREATE INDEX IF NOT EXISTS idx_users_login ON users(login);
            CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
            CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status_id);
            CREATE INDEX IF NOT EXISTS idx_orders_user_created ON orders(user_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_request_log_order ON request_log(order_id, changed_at);
            """
        )

        # Справочники
        cur.executemany(
            "INSERT OR IGNORE INTO roles (id, code, name) VALUES (?, ?, ?)",
            [(1, "user", "Покупатель"), (2, "admin", "Администратор")],
        )
        cur.executemany(
            "INSERT OR IGNORE INTO statuses (id, code, name) VALUES (?, ?, ?)",
            [
                (1, "new", "Новый"),
                (2, "processing", "В обработке"),
                (3, "shipped", "Отправлен"),
                (4, "completed", "Выполнен"),
            ],
        )

        # Каталог одежды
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

        # Демо-пользователи
        demo_users = [
            (
                "user123",
                generate_password_hash("password123"),
                "Иванов Алексей Сергеевич",
                "8(916)555-12-34",
                "user123@styleflow.ru",
                1,
            ),
            (
                "admin123",
                generate_password_hash("admin12345"),
                "Петрова Мария Андреевна",
                "8(926)777-88-99",
                "admin@styleflow.ru",
                2,
            ),
            (
                "anna2026",
                generate_password_hash("password123"),
                "Смирнова Анна Викторовна",
                "8(903)412-55-18",
                "anna@styleflow.ru",
                1,
            ),
            (
                "dmitry99",
                generate_password_hash("password123"),
                "Козлов Дмитрий Олегович",
                "8(985)301-44-70",
                "dmitry@styleflow.ru",
                1,
            ),
        ]
        for login_val, pw_hash, full_name, phone, email, role_id in demo_users:
            if (
                cur.execute(
                    "SELECT id FROM users WHERE login = ?", (login_val,)
                ).fetchone()
                is None
            ):
                cur.execute(
                    """
                    INSERT INTO users (login, password_hash, full_name, phone, email, role_id)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (login_val, pw_hash, full_name, phone, email, role_id),
                )

        # Демо-заказы, если таблица пуста
        if cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            u_map = {
                row["login"]: row["id"]
                for row in cur.execute("SELECT id, login FROM users").fetchall()
            }
            u1 = u_map.get("user123", 1)
            u_anna = u_map.get("anna2026", u1)
            u_dmitry = u_map.get("dmitry99", u1)

            cur.executemany(
                """
                INSERT INTO orders (
                    user_id, product_id, status_id, size,
                    delivery_date, payment_method, total_price
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (u1, 1, 1, "L", "2026-12-10", "Онлайн", 4590.00),
                    (u1, 3, 2, "M", "2026-12-12", "Карта при получении", 5490.00),
                    (u1, 4, 4, "L", "2026-12-01", "Наличные", 1890.00),
                    (u_anna, 2, 1, "S", "2026-12-14", "Онлайн", 8990.00),
                    (u_anna, 5, 3, "M", "2026-12-11", "Карта при получении", 6290.00),
                    (u_dmitry, 6, 2, "XL", "2026-12-15", "Онлайн", 5190.00),
                    (u_dmitry, 1, 4, "L", "2026-12-02", "Наличные", 4590.00),
                    (u_anna, 4, 3, "S", "2026-12-09", "Онлайн", 1890.00),
                    (u1, 2, 2, "L", "2026-12-18", "Карта при получении", 8990.00),
                    (u_dmitry, 3, 1, "M", "2026-12-20", "Онлайн", 5490.00),
                    (u_anna, 6, 4, "M", "2026-12-03", "Наличные", 5190.00),
                ],
            )

        # Заполняем базовый журнал request_log для существующих заказов без истории
        admin_row = cur.execute(
            "SELECT u.id FROM users u JOIN roles r ON r.id = u.role_id WHERE r.code = 'admin' LIMIT 1"
        ).fetchone()
        admin_id = admin_row["id"] if admin_row else 1

        orders_without_log = cur.execute(
            """
            SELECT o.id, o.user_id, o.status_id, o.created_at
            FROM orders o
            LEFT JOIN request_log rl ON rl.order_id = o.id
            WHERE rl.id IS NULL
            """
        ).fetchall()

        for ord_row in orders_without_log:
            # 1) Запись о создании заказа (NULL -> Новый)
            cur.execute(
                """
                INSERT INTO request_log (order_id, old_status_id, new_status_id, changed_by, changed_at)
                VALUES (?, NULL, 1, ?, ?)
                """,
                (ord_row["id"], ord_row["user_id"], ord_row["created_at"]),
            )
            # 2) Если текущий статус уже отличается от «Новый», фиксируем переход администратором
            if ord_row["status_id"] != 1:
                cur.execute(
                    """
                    INSERT INTO request_log (order_id, old_status_id, new_status_id, changed_by)
                    VALUES (?, 1, ?, ?)
                    """,
                    (ord_row["id"], ord_row["status_id"], admin_id),
                )

        conn.commit()
    finally:
        conn.close()


# =============================================================================
# ДЕКОРАТОРЫ И КОНТЕКСТ ШАБЛОНОВ
# =============================================================================


def login_required(view_func):
    """Ограничивает доступ к HTML-маршруту только для авторизованных пользователей."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            flash("Для доступа к этой странице выполните вход в систему.", "error")
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped_view


def admin_required(view_func):
    """Ограничивает доступ к HTML-маршруту только для роли admin."""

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
    """Передает данные текущего пользователя во все шаблоны."""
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
# REST API МАРШРУТЫ (МОДУЛИ 2 И 3)
# =============================================================================


@app.route("/api/check-login")
def api_check_login():
    """Проверка формата и уникальности логина при регистрации."""
    login_val = request.args.get("login", "").strip()
    if not login_val:
        return jsonify({"valid": False, "available": False, "message": "Введите логин."})
    if not LOGIN_REGEX.match(login_val):
        return jsonify(
            {
                "valid": False,
                "available": False,
                "message": "Только латинские буквы и цифры, минимум 6 символов.",
            }
        )

    db = get_db()
    exists = db.execute(
        "SELECT id FROM users WHERE LOWER(login) = LOWER(?)", (login_val,)
    ).fetchone()
    if exists is not None:
        return jsonify(
            {
                "valid": True,
                "available": False,
                "message": f"Логин «{login_val}» уже занят. Выберите другой.",
            }
        )
    return jsonify(
        {
            "valid": True,
            "available": True,
            "message": f"Логин «{login_val}» свободен и доступен для регистрации.",
        }
    )


@app.route("/api/orders", methods=["GET", "POST"])
def api_orders():
    """REST API для получения списка заказов с фильтрами и создания нового заказа."""
    if "user_id" not in session:
        return jsonify({"error": "Требуется авторизация."}), 401

    db = get_db()

    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
        product_id = payload.get("product_id")
        size_val = str(payload.get("size", "")).strip()
        delivery_date_val = str(payload.get("delivery_date", "")).strip()
        payment_val = str(payload.get("payment_method", "")).strip()

        if not isinstance(product_id, int):
            return jsonify({"error": "Укажите числовой идентификатор товара (product_id)."}), 400

        product = db.execute(
            "SELECT id, name, price FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        if product is None:
            return jsonify({"error": "Товар не найден в каталоге."}), 404

        if size_val not in ALLOWED_SIZES:
            return jsonify({"error": "Недопустимый размер (S, M, L, XL)."}), 400

        try:
            date.fromisoformat(delivery_date_val)
        except ValueError:
            return jsonify({"error": "Некорректная дата доставки (ожидается YYYY-MM-DD)."}), 400

        if payment_val not in ALLOWED_PAYMENTS:
            return jsonify({"error": "Некорректный способ оплаты."}), 400

        try:
            cur = db.execute(
                """
                INSERT INTO orders (
                    user_id, product_id, status_id, size,
                    delivery_date, payment_method, total_price
                )
                VALUES (?, ?, 1, ?, ?, ?, ?)
                """,
                (
                    session["user_id"],
                    product["id"],
                    size_val,
                    delivery_date_val,
                    payment_val,
                    product["price"],
                ),
            )
            new_order_id = cur.lastrowid
            db.execute(
                """
                INSERT INTO request_log (order_id, old_status_id, new_status_id, changed_by)
                VALUES (?, NULL, 1, ?)
                """,
                (new_order_id, session["user_id"]),
            )
            db.commit()
            return (
                jsonify(
                    {
                        "id": new_order_id,
                        "product_name": product["name"],
                        "size": size_val,
                        "delivery_date": delivery_date_val,
                        "payment_method": payment_val,
                        "total_price": product["price"],
                        "status": "Новый",
                    }
                ),
                201,
            )
        except sqlite3.Error as exc:
            return jsonify({"error": f"Ошибка БД: {exc}"}), 500

    # GET /api/orders?status=...&from=YYYY-MM-DD&to=YYYY-MM-DD
    status_code = request.args.get("status", "").strip()
    date_from = request.args.get("from", "").strip()
    date_to = request.args.get("to", "").strip()

    where_clauses = []
    params = []

    if session.get("role_code") != "admin":
        where_clauses.append("o.user_id = ?")
        params.append(session["user_id"])

    if status_code and status_code != "all":
        where_clauses.append("s.code = ?")
        params.append(status_code)

    if date_from:
        where_clauses.append("o.delivery_date >= ?")
        params.append(date_from)

    if date_to:
        where_clauses.append("o.delivery_date <= ?")
        params.append(date_to)

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    rows = db.execute(
        f"""
        SELECT
            o.id,
            u.full_name AS client_name,
            u.login AS client_login,
            p.name AS product_name,
            o.size,
            o.delivery_date,
            o.payment_method,
            o.total_price,
            s.code AS status_code,
            s.name AS status_name,
            o.created_at
        FROM orders o
        JOIN users u ON u.id = o.user_id
        JOIN products p ON p.id = o.product_id
        JOIN statuses s ON s.id = o.status_id
        {where_sql}
        ORDER BY o.id DESC
        """,
        params,
    ).fetchall()

    return jsonify({"count": len(rows), "orders": [dict(r) for r in rows]})


@app.route("/api/orders/<int:order_id>/history")
def api_order_history(order_id: int):
    """Возвращает журнал смены статусов (request_log) для выбранного заказа."""
    if "user_id" not in session:
        return jsonify({"error": "Требуется авторизация."}), 401

    db = get_db()
    order_row = db.execute(
        """
        SELECT o.id, o.user_id, p.name AS product_name, s.name AS current_status
        FROM orders o
        JOIN products p ON p.id = o.product_id
        JOIN statuses s ON s.id = o.status_id
        WHERE o.id = ?
        """,
        (order_id,),
    ).fetchone()

    if order_row is None:
        return jsonify({"error": "Заказ не найден."}), 404

    if (
        session.get("role_code") != "admin"
        and order_row["user_id"] != session["user_id"]
    ):
        return jsonify({"error": "Доступ к истории этого заказа запрещён."}), 403

    history_rows = db.execute(
        """
        SELECT
            rl.id,
            COALESCE(s_old.name, 'Создание заказа') AS old_status,
            s_new.name AS new_status,
            s_new.code AS new_status_code,
            u.full_name AS changed_by_name,
            u.login AS changed_by_login,
            rl.changed_at
        FROM request_log rl
        LEFT JOIN statuses s_old ON s_old.id = rl.old_status_id
        JOIN statuses s_new ON s_new.id = rl.new_status_id
        JOIN users u ON u.id = rl.changed_by
        WHERE rl.order_id = ?
        ORDER BY rl.id ASC
        """,
        (order_id,),
    ).fetchall()

    return jsonify(
        {
            "order_id": order_row["id"],
            "product_name": order_row["product_name"],
            "current_status": order_row["current_status"],
            "history": [dict(r) for r in history_rows],
        }
    )


# =============================================================================
# HTML-МАРШРУТЫ ПРИЛОЖЕНИЯ
# =============================================================================


@app.route("/")
def index():
    """Главная страница со слайдером (4 баннера) и каталогом одежды."""
    db = get_db()
    products = db.execute("SELECT * FROM products ORDER BY id ASC").fetchall()
    return render_template("index.html", products=products)


@app.route("/register", methods=["GET", "POST"])
def register():
    """Регистрация покупателя с клиентской и серверной валидацией."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    form_data = {"login": "", "full_name": "", "phone": "", "email": ""}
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
    """Авторизация по логину и паролю."""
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
    """Завершение сессии пользователя."""
    session.clear()
    flash("Вы успешно вышли из учетной записи.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard", methods=["GET", "POST"])
@login_required
def dashboard():
    """Личный кабинет покупателя: создание заказов, просмотр таблицы и истории статусов."""
    db = get_db()
    products = db.execute("SELECT * FROM products ORDER BY id ASC").fetchall()
    errors = []
    selected_product_id = request.args.get("product_id", type=int)

    if request.method == "POST":
        product_id_raw = request.form.get("product_id", "").strip()
        size_val = request.form.get("size", "").strip()
        delivery_date_val = request.form.get("delivery_date", "").strip()
        payment_val = request.form.get("payment_method", "").strip()

        product = None
        if not product_id_raw.isdigit():
            errors.append("Выберите корректный товар из каталога.")
        else:
            selected_product_id = int(product_id_raw)
            product = db.execute(
                "SELECT id, price FROM products WHERE id = ?", (selected_product_id,)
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

                cur = db.execute(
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
                new_order_id = cur.lastrowid
                db.execute(
                    """
                    INSERT INTO request_log (order_id, old_status_id, new_status_id, changed_by)
                    VALUES (?, NULL, ?, ?)
                    """,
                    (new_order_id, status_id, session["user_id"]),
                )
                db.commit()
                flash(
                    f"Заказ #{new_order_id} успешно оформлен со статусом «Новый»!",
                    "success",
                )
                return redirect(url_for("dashboard"))
            except sqlite3.Error as exc:
                errors.append(f"Не удалось создать заказ: {exc}")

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
        selected_product_id=selected_product_id,
    )


@app.route("/admin")
@admin_required
def admin_panel():
    """Панель администратора с фильтрацией, поиском, пагинацией и историей статусов."""
    db = get_db()
    statuses = db.execute("SELECT * FROM statuses ORDER BY id ASC").fetchall()

    selected_status = request.args.get("status", "all").strip()
    search_query = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    if page < 1:
        page = 1

    where_clauses = []
    params = []

    if selected_status and selected_status != "all":
        where_clauses.append("s.code = ?")
        params.append(selected_status)

    if search_query:
        like_pattern = f"%{search_query}%"
        where_clauses.append(
            "(LOWER(u.full_name) LIKE LOWER(?) OR LOWER(u.login) LIKE LOWER(?) "
            "OR u.phone LIKE ? OR LOWER(p.name) LIKE LOWER(?))"
        )
        params.extend([like_pattern, like_pattern, like_pattern, like_pattern])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    total_filtered = db.execute(
        f"""
        SELECT COUNT(*)
        FROM orders o
        JOIN users u ON u.id = o.user_id
        JOIN products p ON p.id = o.product_id
        JOIN statuses s ON s.id = o.status_id
        {where_sql}
        """,
        params,
    ).fetchone()[0]

    total_pages = max(1, math.ceil(total_filtered / ADMIN_PER_PAGE))
    if page > total_pages:
        page = total_pages
    offset = (page - 1) * ADMIN_PER_PAGE

    orders_page = db.execute(
        f"""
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
        {where_sql}
        ORDER BY o.id DESC
        LIMIT ? OFFSET ?
        """,
        params + [ADMIN_PER_PAGE, offset],
    ).fetchall()

    stats_rows = db.execute(
        """
        SELECT s.code, s.name, COUNT(o.id) AS cnt
        FROM statuses s
        LEFT JOIN orders o ON o.status_id = s.id
        GROUP BY s.id, s.code, s.name
        ORDER BY s.id ASC
        """
    ).fetchall()
    total_all = sum(row["cnt"] for row in stats_rows)

    return render_template(
        "admin.html",
        orders=orders_page,
        statuses=statuses,
        stats_rows=stats_rows,
        total_all=total_all,
        selected_status=selected_status,
        search_query=search_query,
        page=page,
        total_pages=total_pages,
        total_filtered=total_filtered,
    )


@app.route("/admin/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def admin_update_status(order_id: int):
    """Обновляет статус заказа и фиксирует запись аудита в таблице request_log."""
    status_id_raw = request.form.get("status_id", "").strip()
    return_status = request.form.get("return_status", "all").strip()
    return_q = request.form.get("return_q", "").strip()
    return_page = request.form.get("return_page", "1").strip()

    redirect_kwargs = {}
    if return_status and return_status != "all":
        redirect_kwargs["status"] = return_status
    if return_q:
        redirect_kwargs["q"] = return_q
    if return_page.isdigit() and int(return_page) > 1:
        redirect_kwargs["page"] = int(return_page)

    if not status_id_raw.isdigit():
        flash("Указан некорректный статус заказа.", "error")
        return redirect(url_for("admin_panel", **redirect_kwargs))

    db = get_db()
    status_row = db.execute(
        "SELECT id, name FROM statuses WHERE id = ?", (int(status_id_raw),)
    ).fetchone()
    order_row = db.execute(
        "SELECT id, status_id FROM orders WHERE id = ?", (order_id,)
    ).fetchone()

    if status_row is None or order_row is None:
        flash("Заказ или статус не найден в базе данных.", "error")
        return redirect(url_for("admin_panel", **redirect_kwargs))

    old_status_id = order_row["status_id"]
    if old_status_id == status_row["id"]:
        flash(f"Заказ #{order_id} уже имеет статус «{status_row['name']}».", "success")
        return redirect(url_for("admin_panel", **redirect_kwargs))

    try:
        db.execute(
            "UPDATE orders SET status_id = ? WHERE id = ?",
            (status_row["id"], order_id),
        )
        db.execute(
            """
            INSERT INTO request_log (order_id, old_status_id, new_status_id, changed_by)
            VALUES (?, ?, ?, ?)
            """,
            (order_id, old_status_id, status_row["id"], session["user_id"]),
        )
        db.commit()
        flash(
            f"Статус заказа #{order_id} обновлён на «{status_row['name']}» и записан в журнал.",
            "success",
        )
    except sqlite3.Error as exc:
        flash(f"Ошибка при обновлении статуса: {exc}", "error")

    return redirect(url_for("admin_panel", **redirect_kwargs))


init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
