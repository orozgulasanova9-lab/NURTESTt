import json
import os
import random
import sqlite3
from functools import wraps
from urllib.parse import quote

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template_string,
    request,
    session,
    url_for,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "nurtest-secret-2026")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "nurtest.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_column(db, table, column, definition):
    cols = [r["name"] for r in db.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            platform_name TEXT NOT NULL DEFAULT 'NURtest',
            teacher_pin TEXT NOT NULL DEFAULT '1234',
            admin_pin TEXT NOT NULL DEFAULT '9999',
            theme_mode TEXT NOT NULL DEFAULT 'crimson-dark',
            time_per_question INTEGER NOT NULL DEFAULT 30,
            shuffle_questions INTEGER NOT NULL DEFAULT 0,
            shuffle_options INTEGER NOT NULL DEFAULT 0,
            show_correct_answers INTEGER NOT NULL DEFAULT 1,
            show_grade INTEGER NOT NULL DEFAULT 1,
            auto_submit INTEGER NOT NULL DEFAULT 1,
            passing_score INTEGER NOT NULL DEFAULT 60,
            max_attempts INTEGER NOT NULL DEFAULT 1
        );
        INSERT OR IGNORE INTO settings (id) VALUES (1);

        CREATE TABLE IF NOT EXISTS tests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            subject TEXT NOT NULL DEFAULT 'Общий',
            questions_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS sessions (
            code TEXT PRIMARY KEY,
            test_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'lobby',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS participants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            nickname TEXT NOT NULL,
            score INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL DEFAULT 0,
            submitted INTEGER NOT NULL DEFAULT 0,
            answers_json TEXT NOT NULL DEFAULT '{}',
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    ensure_column(db, "settings", "admin_pin", "TEXT NOT NULL DEFAULT '9999'")
    ensure_column(db, "settings", "shuffle_options", "INTEGER NOT NULL DEFAULT 0")
    ensure_column(db, "settings", "show_grade", "INTEGER NOT NULL DEFAULT 1")
    ensure_column(db, "settings", "auto_submit", "INTEGER NOT NULL DEFAULT 1")
    ensure_column(db, "settings", "passing_score", "INTEGER NOT NULL DEFAULT 60")
    ensure_column(db, "sessions", "test_id", "INTEGER NOT NULL DEFAULT 0")
    ensure_column(db, "sessions", "status", "TEXT NOT NULL DEFAULT 'lobby'")
    db.commit()
    db.close()


def get_settings():
    db = get_db()
    row = db.execute("SELECT * FROM settings WHERE id = 1").fetchone()
    db.close()
    defaults = {
        "platform_name": "NURtest",
        "teacher_pin": "1234",
        "admin_pin": "9999",
        "theme_mode": "crimson-dark",
        "time_per_question": 30,
        "shuffle_questions": 0,
        "shuffle_options": 0,
        "show_correct_answers": 1,
        "show_grade": 1,
        "auto_submit": 1,
        "passing_score": 60,
        "max_attempts": 1,
    }
    if row:
        defaults.update(dict(row))
    return defaults


def teacher_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("is_teacher"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated


BASE_CSS = """
:root {
  --bg: #090507; --panel: #15090e; --panel-2: #210d15; --border: #3d1423;
  --text: #fff5f7; --muted: #b88d98; --accent: #e11d48; --accent-hover: #be123c;
  --accent-soft: rgba(225,29,72,.16); --ok: #22c55e; --warn: #f59e0b;
}
body.theme-obsidian {
  --bg: #08090c; --panel: #11131a; --panel-2: #191c26; --border: #2a2f3d;
  --text: #f8fafc; --muted: #94a3b8; --accent: #ef4444; --accent-hover: #dc2626;
  --accent-soft: rgba(239,68,68,.15);
}
body.theme-light-crimson {
  --bg: #fff7f8; --panel: #ffffff; --panel-2: #ffeef1; --border: #f3c6d0;
  --text: #1f0910; --muted: #6e3b49; --accent: #e11d48; --accent-hover: #be123c;
  --accent-soft: rgba(225,29,72,.1);
}
* { box-sizing: border-box; }
body {
  margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  background: radial-gradient(circle at top right, rgba(225,29,72,.14), transparent 45%), var(--bg);
  color: var(--text); min-height: 100vh;
}
a { color: inherit; text-decoration: none; }
.container { max-width: 1120px; margin: 0 auto; padding: 20px; }
.topbar {
  display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; align-items: center;
  background: var(--panel); border: 1px solid var(--border); border-radius: 16px;
  padding: 14px 20px; margin-bottom: 20px;
}
.brand { display: flex; align-items: center; gap: 12px; }
.logo-svg { width: 44px; height: 44px; border-radius: 13px; flex-shrink: 0; box-shadow: 0 6px 20px rgba(225,29,72,.35); }
.brand-title { font-weight: 900; font-size: 19px; display: flex; align-items: center; gap: 6px; }
.brand-title span.tag {
  font-size: 10px; font-weight: 800; padding: 2px 7px; border-radius: 999px;
  background: var(--accent-soft); color: var(--accent); border: 1px solid var(--border);
}
.nav { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  padding: 10px 16px; border-radius: 12px; border: 1px solid var(--border);
  background: var(--panel-2); color: var(--text); font-weight: 600; font-size: 14px; cursor: pointer;
}
.btn:hover { border-color: var(--accent); }
.btn-primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.btn-primary:hover { background: var(--accent-hover); }
.btn-danger { background: rgba(239,68,68,.14); border-color: rgba(239,68,68,.45); color: #fda4af; }
.btn-danger:hover { background: var(--accent); color: #fff; }
.btn-sm { padding: 7px 12px; font-size: 13px; border-radius: 10px; }
.grid { display: grid; gap: 16px; }
.grid-4 { grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
.grid-3 { grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
.grid-2 { grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }
.card { background: var(--panel); border: 1px solid var(--border); border-radius: 16px; padding: 18px; }
.kpi-val { font-size: 28px; font-weight: 800; color: var(--accent); margin-top: 6px; }
.kpi-ok { color: var(--ok); }
.kpi-warn { color: var(--warn); }
.muted { color: var(--muted); font-size: 14px; }
input, select {
  width: 100%; padding: 11px 13px; border-radius: 11px;
  border: 1px solid var(--border); background: var(--panel-2); color: var(--text); font-size: 14px; margin-top: 6px;
}
label { display: block; font-size: 13px; font-weight: 600; color: var(--muted); margin-top: 12px; }
.badge {
  display: inline-block; padding: 4px 10px; border-radius: 999px;
  font-size: 12px; font-weight: 700; background: var(--accent-soft); color: var(--accent);
}
.badge-live { background: rgba(34,197,94,.16); color: var(--ok); }
.badge-warn { background: rgba(245,158,11,.16); color: var(--warn); }
table { width: 100%; border-collapse: collapse; margin-top: 10px; }
th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); font-size: 14px; }
th { color: var(--muted); font-size: 12px; text-transform: uppercase; }
.code-big {
  font-size: 38px; font-weight: 900; letter-spacing: 6px; color: var(--accent);
  background: var(--panel-2); border: 1px dashed var(--accent); border-radius: 14px;
  padding: 14px 20px; text-align: center; margin: 12px 0;
}
.q-block { background: var(--panel-2); border: 1px solid var(--border); border-radius: 14px; padding: 14px; margin-top: 12px; }
.opt-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; }
.alert { padding: 12px 14px; border-radius: 12px; margin-bottom: 14px; background: var(--accent-soft); border: 1px solid var(--accent); font-size: 14px; }
.lobby-chip { display: inline-flex; padding: 8px 14px; border-radius: 999px; background: var(--panel-2); border: 1px solid var(--border); font-weight: 600; font-size: 14px; }
.check-row {
  display: flex; align-items: center; gap: 10px; color: var(--text); cursor: pointer;
  margin-top: 10px; padding: 10px 12px; border-radius: 10px; background: var(--panel-2); border: 1px solid var(--border);
}
.check-row input { width: auto; margin: 0; }
"""

LOGO_SVG = """
<svg class="logo-svg" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="nurGrad" x1="0" y1="0" x2="48" y2="48" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#ff2a5f"/>
      <stop offset="55%" stop-color="#e11d48"/>
      <stop offset="100%" stop-color="#7f1d1d"/>
    </linearGradient>
  </defs>
  <rect width="48" height="48" rx="13" fill="url(#nurGrad)"/>
  <path d="M13 33V15L24 33V15" stroke="#ffffff" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M29.5 23.5L33 27L39.5 18.5" stroke="#ffe4e6" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""

LAYOUT_TOP = """<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ s.platform_name }} — {{ title }}</title>
  <style>{{ css }}</style>
</head>
<body class="theme-{{ s.theme_mode }}">
<div class="container">
  <div class="topbar">
    <a class="brand" href="{{ url_for('home') }}">
      {{ logo_svg|safe }}
      <div>
        <div class="brand-title"><span>{{ s.platform_name }}</span><span class="tag">LIVE</span></div>
        <div class="muted" style="font-size:12px;">Лобби • Код и QR-вход • Отчёты</div>
      </div>
    </a>
    <div class="nav">
      <a class="btn btn-sm" href="{{ url_for('join_page') }}">Вход ученика</a>
      {% if session.get('is_teacher') %}
        <a class="btn btn-sm" href="{{ url_for('dashboard') }}">Кабинет</a>
        <a class="btn btn-sm btn-primary" href="{{ url_for('create_test') }}">+ Создать тест</a>
        <a class="btn btn-sm" href="{{ url_for('settings_page') }}">Настройки</a>
        <a class="btn btn-sm" href="{{ url_for('logout') }}">Выйти</a>
      {% else %}
        <a class="btn btn-sm btn-primary" href="{{ url_for('login') }}">Вход учителя</a>
      {% endif %}
      <a class="btn btn-sm" href="{{ url_for('admin_panel') }}">Админ</a>
    </div>
  </div>
"""

LAYOUT_BOTTOM = """
</div>
</body>
</html>
"""


def render_page(body, s, title, **ctx):
    return render_template_string(
        LAYOUT_TOP + body + LAYOUT_BOTTOM,
        s=s,
        css=BASE_CSS,
        logo_svg=LOGO_SVG,
        title=title,
        **ctx,
    )


@app.route("/")
def home():
    return redirect(url_for("dashboard") if session.get("is_teacher") else url_for("join_page"))


@app.route("/login", methods=["GET", "POST"])
def login():
    s = get_settings()
    error = None
    if request.method == "POST":
        if request.form.get("pin", "").strip() == s["teacher_pin"]:
            session["is_teacher"] = True
            return redirect(url_for("dashboard"))
        error = "Неверный PIN-код учителя."
    body = """
    <div class="card" style="max-width:420px;margin:40px auto;">
      <span class="badge">КАБИНЕТ УЧИТЕЛЯ</span>
      <h2 style="margin:10px 0 6px;">Вход в {{ s.platform_name }}</h2>
      <p class="muted">PIN-код по умолчанию: <b>1234</b>.</p>
      {% if error %}<div class="alert">{{ error }}</div>{% endif %}
      <form method="post">
        <label>PIN-код</label>
        <input type="password" name="pin" placeholder="Nurik" required autofocus>
        <button class="btn btn-primary" style="width:100%;margin-top:16px;" type="submit">Войти</button>
      </form>
    </div>
    """
    return render_page(body, s=s, title="Вход учителя", error=error)


@app.route("/logout")
def logout():
    session.pop("is_teacher", None)
    return redirect(url_for("login"))


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    s = get_settings()
    error = None
    if request.method == "POST":
        if request.form.get("pin", "").strip() == s["admin_pin"]:
            session["is_admin"] = True
            return redirect(url_for("admin_panel"))
        error = "Неверный админский PIN-код."
    body = """
    <div class="card" style="max-width:420px;margin:40px auto;">
      <span class="badge badge-warn">АДМИН-ПАНЕЛЬ</span>
      <h2 style="margin:10px 0 6px;">Вход администратора</h2>
      <p class="muted">PIN-код по умолчанию: <b>9999</b>.</p>
      {% if error %}<div class="alert">{{ error }}</div>{% endif %}
      <form method="post">
        <label>Админ PIN-код</label>
        <input type="password" name="pin" placeholder="9999" required autofocus>
        <button class="btn btn-primary" style="width:100%;margin-top:16px;" type="submit">Войти</button>
      </form>
    </div>
    """
    return render_page(body, s=s, title="Вход админа", error=error)


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("home"))


@app.route("/admin", methods=["GET", "POST"])
@admin_required
def admin_panel():
    s = get_settings()
    msg = None
    db = get_db()
    if request.method == "POST":
        action = request.form.get("action", "save_admin")
        if action == "save_admin":
            platform_name = request.form.get("platform_name", "NURtest").strip() or "NURtest"
            teacher_pin = request.form.get("teacher_pin", "1234").strip() or "1234"
            admin_pin = request.form.get("admin_pin", "9999").strip() or "9999"
            db.execute(
                "UPDATE settings SET platform_name = ?, teacher_pin = ?, admin_pin = ? WHERE id = 1",
                (platform_name, teacher_pin, admin_pin),
            )
            db.commit()
            s = get_settings()
            msg = "Админские настройки сохранены."
        elif action == "clear_sessions":
            db.execute("DELETE FROM participants")
            db.execute("DELETE FROM sessions")
            db.commit()
            msg = "Все комнаты и результаты очищены."

    total_tests = db.execute("SELECT COUNT(*) AS c FROM tests").fetchone()["c"]
    total_sessions = db.execute("SELECT COUNT(*) AS c FROM sessions").fetchone()["c"]
    total_players = db.execute("SELECT COUNT(*) AS c FROM participants").fetchone()["c"]
    db.close()

    body = """
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <div>
        <span class="badge badge-warn">АДМИН-ПАНЕЛЬ</span>
        <h2 style="margin:6px 0 0;">Управление {{ s.platform_name }}</h2>
      </div>
      <a class="btn btn-sm" href="{{ url_for('admin_logout') }}">Выйти из админки</a>
    </div>
    {% if msg %}<div class="alert">{{ msg }}</div>{% endif %}
    <div class="grid grid-3" style="margin-bottom:18px;">
      <div class="card"><div class="muted">Всего тестов</div><div class="kpi-val">{{ total_tests }}</div></div>
      <div class="card"><div class="muted">Всего комнат</div><div class="kpi-val">{{ total_sessions }}</div></div>
      <div class="card"><div class="muted">Всего учеников</div><div class="kpi-val">{{ total_players }}</div></div>
    </div>
    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin:0 0 6px;">Брендинг и доступ</h3>
        <form method="post">
          <input type="hidden" name="action" value="save_admin">
          <label>Название платформы</label>
          <input type="text" name="platform_name" value="{{ s.platform_name }}" required>
          <label>PIN-код учителя</label>
          <input type="text" name="teacher_pin" value="{{ s.teacher_pin }}" required>
          <label>PIN-код администратора</label>
          <input type="text" name="admin_pin" value="{{ s.admin_pin }}" required>
          <button class="btn btn-primary" style="margin-top:16px;" type="submit">Сохранить</button>
        </form>
      </div>
      <div class="card">
        <h3 style="margin:0 0 6px;">Очистка данных</h3>
        <p class="muted">Удалит все комнаты и результаты учеников. Сами тесты останутся.</p>
        <form method="post" onsubmit="return confirm('Удалить все комнаты и результаты?');">
          <input type="hidden" name="action" value="clear_sessions">
          <button class="btn btn-danger" style="margin-top:12px;" type="submit">Очистить комнаты и результаты</button>
        </form>
      </div>
    </div>
    """
    return render_page(body, s=s, title="Админ-панель", msg=msg, total_tests=total_tests, total_sessions=total_sessions, total_players=total_players)


@app.route("/dashboard")
@teacher_required
def dashboard():
    s = get_settings()
    db = get_db()
    tests = db.execute("SELECT * FROM tests ORDER BY id DESC").fetchall()
    sessions_rows = db.execute(
        """
        SELECT sess.*, t.title,
               (SELECT COUNT(*) FROM participants p WHERE p.code = sess.code) AS players_count,
               (SELECT COUNT(*) FROM participants p WHERE p.code = sess.code AND p.submitted = 1) AS finished_count
        FROM sessions sess
        JOIN tests t ON t.id = sess.test_id
        ORDER BY sess.created_at DESC
        """
    ).fetchall()
    total_participants = db.execute("SELECT COUNT(*) AS c FROM participants").fetchone()["c"]
    db.close()

    status_labels = {
        "lobby": ("В лобби", "badge-warn"),
        "active": ("Идёт тест", "badge-live"),
        "finished": ("Завершён", "badge"),
    }

    body = """
    <div class="grid grid-3" style="margin-bottom:20px;">
      <div class="card"><div class="muted">Создано тестов</div><div class="kpi-val">{{ tests|length }}</div></div>
      <div class="card"><div class="muted">Комнат запущено</div><div class="kpi-val">{{ sessions_rows|length }}</div></div>
      <div class="card"><div class="muted">Подключений учеников</div><div class="kpi-val">{{ total_participants }}</div></div>
    </div>
    <div class="grid grid-2">
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <h3 style="margin:0;">Мои тесты</h3>
          <a class="btn btn-sm btn-primary" href="{{ url_for('create_test') }}">+ Новый тест</a>
        </div>
        {% if tests %}
          <table>
            <thead><tr><th>Название</th><th>Вопросов</th><th>Действие</th></tr></thead>
            <tbody>
            {% for t in tests %}
              {% set qs = t['questions_json']|fromjson %}
              <tr>
                <td><b>{{ t['title'] }}</b><br><span class="muted" style="font-size:12px;">{{ t['subject'] }}</span></td>
                <td>{{ qs|length }}</td>
                <td>
                  <form method="post" action="{{ url_for('start_session', test_id=t['id']) }}" style="display:inline;">
                    <button class="btn btn-sm btn-primary" type="submit">Открыть лобби</button>
                  </form>
                </td>
              </tr>
            {% endfor %}
            </tbody>
          </table>
        {% else %}
          <p class="muted" style="margin-top:14px;">Тестов пока нет.</p>
        {% endif %}
      </div>
      <div class="card">
        <h3 style="margin:0 0 10px;">Комнаты и отчёты</h3>
        {% if sessions_rows %}
          <table>
            <thead><tr><th>Код</th><th>Тест</th><th>Ответили</th><th>Статус</th></tr></thead>
            <tbody>
            {% for r in sessions_rows %}
              {% set st = status_labels.get(r['status'], (r['status'], 'badge')) %}
              <tr>
                <td><a href="{{ url_for('host_room', code=r['code']) }}"><b>{{ r['code'] }}</b></a></td>
                <td>{{ r['title'] }}</td>
                <td>{{ r['finished_count'] }} / {{ r['players_count'] }}</td>
                <td>
                  <span class="badge {{ st[1] }}">{{ st[0] }}</span>
                  <a class="btn btn-sm" style="margin-left:6px;" href="{{ url_for('host_room', code=r['code']) }}">Открыть</a>
                </td>
              </tr>
            {% endfor %}
            </tbody>
          </table>
        {% else %}
          <p class="muted">Запущенных комнат пока нет.</p>
        {% endif %}
      </div>
    </div>
    """
    return render_page(body, s=s, title="Панель учителя", tests=tests, sessions_rows=sessions_rows, total_participants=total_participants, status_labels=status_labels)


@app.route("/tests/new", methods=["GET", "POST"])
@teacher_required
def create_test():
    s = get_settings()
    error = None
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        subject = request.form.get("subject", "Общий").strip() or "Общий"
        q_texts = request.form.getlist("q_text")
        opt_a = request.form.getlist("opt_a")
        opt_b = request.form.getlist("opt_b")
        opt_c = request.form.getlist("opt_c")
        opt_d = request.form.getlist("opt_d")
        corrects = request.form.getlist("correct")

        questions = []
        for i, qt in enumerate(q_texts):
            if qt.strip():
                questions.append({
                    "question": qt.strip(),
                    "options": {
                        "A": opt_a[i].strip() if i < len(opt_a) else "",
                        "B": opt_b[i].strip() if i < len(opt_b) else "",
                        "C": opt_c[i].strip() if i < len(opt_c) else "",
                        "D": opt_d[i].strip() if i < len(opt_d) else "",
                    },
                    "correct": corrects[i] if i < len(corrects) else "A",
                })
        if not title or not questions:
            error = "Укажите название теста и хотя бы один вопрос."
        else:
            db = get_db()
            db.execute("INSERT INTO tests (title, subject, questions_json) VALUES (?, ?, ?)", (title, subject, json.dumps(questions, ensure_ascii=False)))
            db.commit()
            db.close()
            return redirect(url_for("dashboard"))

    body = """
    <div class="card">
      <h2 style="margin:0 0 6px;">Создать тест</h2>
      {% if error %}<div class="alert">{{ error }}</div>{% endif %}
      <form method="post">
        <div class="grid grid-2">
          <div><label>Название теста</label><input type="text" name="title" required></div>
          <div><label>Предмет</label><input type="text" name="subject" placeholder="Общий"></div>
        </div>
        <div id="questionsContainer">
          <div class="q-block">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <b class="q-title">Вопрос 1</b>
              <button type="button" class="btn btn-sm btn-danger del-q-btn" onclick="removeQ(this)">Удалить вопрос</button>
            </div>
            <label>Текст вопроса</label><input type="text" name="q_text" required>
            <div class="opt-grid">
              <div><label>Вариант A</label><input type="text" name="opt_a" required></div>
              <div><label>Вариант B</label><input type="text" name="opt_b" required></div>
              <div><label>Вариант C</label><input type="text" name="opt_c" required></div>
              <div><label>Вариант D</label><input type="text" name="opt_d" required></div>
            </div>
            <label>Правильный ответ</label>
            <select name="correct"><option value="A">A</option><option value="B">B</option><option value="C">C</option><option value="D">D</option></select>
          </div>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:10px;margin-top:18px;">
          <button type="button" class="btn" onclick="addQuestion()">+ Добавить вопрос</button>
          <button type="submit" class="btn btn-primary">Сохранить тест</button>
        </div>
      </form>
    </div>
    <script>
      function renumberQuestions() {
        const blocks = Array.from(document.querySelectorAll("#questionsContainer .q-block"));
        blocks.forEach((blk, idx) => {
          blk.querySelector(".q-title").textContent = "Вопрос " + (idx + 1);
          blk.querySelector(".del-q-btn").style.display = blocks.length > 1 ? "inline-flex" : "none";
        });
      }
      function addQuestion() {
        const div = document.createElement("div");
        div.className = "q-block";
        div.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <b class="q-title">Вопрос</b>
            <button type="button" class="btn btn-sm btn-danger del-q-btn" onclick="removeQ(this)">Удалить вопрос</button>
          </div>
          <label>Текст вопроса</label><input type="text" name="q_text" required>
          <div class="opt-grid">
            <div><label>Вариант A</label><input type="text" name="opt_a" required></div>
            <div><label>Вариант B</label><input type="text" name="opt_b" required></div>
            <div><label>Вариант C</label><input type="text" name="opt_c" required></div>
            <div><label>Вариант D</label><input type="text" name="opt_d" required></div>
          </div>
          <label>Правильный ответ</label>
          <select name="correct"><option value="A">A</option><option value="B">B</option><option value="C">C</option><option value="D">D</option></select>
        `;
        document.getElementById("questionsContainer").appendChild(div);
        renumberQuestions();
      }
      function removeQ(btn) {
        const c = document.getElementById("questionsContainer");
        if (c.children.length > 1) { btn.closest(".q-block").remove(); renumberQuestions(); }
      }
      renumberQuestions();
    </script>
    """
    return render_page(body, s=s, title="Новый тест", error=error)


@app.route("/session/start/<int:test_id>", methods=["POST"])
@teacher_required
def start_session(test_id):
    db = get_db()
    if not db.execute("SELECT id FROM tests WHERE id = ?", (test_id,)).fetchone():
        db.close()
        return redirect(url_for("dashboard"))
    code = f"{random.randint(100000, 999999)}"
    while db.execute("SELECT 1 FROM sessions WHERE code = ?", (code,)).fetchone():
        code = f"{random.randint(100000, 999999)}"
    db.execute("INSERT INTO sessions (code, test_id, status) VALUES (?, ?, 'lobby')", (code, test_id))
    db.commit()
    db.close()
    return redirect(url_for("host_room", code=code))


@app.route("/room/<code>/launch", methods=["POST"])
@teacher_required
def launch_session_test(code):
    db = get_db()
    sess = db.execute("SELECT * FROM sessions WHERE code = ?", (code,)).fetchone()
    if sess:
        test = db.execute("SELECT questions_json FROM tests WHERE id = ?", (sess["test_id"],)).fetchone()
        total_q = len(json.loads(test["questions_json"])) if test else 0
        db.execute("UPDATE sessions SET status = 'active' WHERE code = ?", (code,))
        db.execute("UPDATE participants SET total = ? WHERE code = ? AND total = 0", (total_q, code))
        db.commit()
    db.close()
    return redirect(url_for("host_room", code=code))


@app.route("/room/<code>/finish", methods=["POST"])
@teacher_required
def finish_session_test(code):
    db = get_db()
    sess = db.execute("SELECT * FROM sessions WHERE code = ?", (code,)).fetchone()
    if sess:
        test = db.execute("SELECT questions_json FROM tests WHERE id = ?", (sess["test_id"],)).fetchone()
        total_q = len(json.loads(test["questions_json"])) if test else 0
        db.execute(
            "UPDATE participants SET total = CASE WHEN total = 0 THEN ? ELSE total END, submitted = 1 WHERE code = ? AND submitted = 0",
            (total_q, code),
        )
        db.execute("UPDATE sessions SET status = 'finished' WHERE code = ?", (code,))
        db.commit()
    db.close()
    return redirect(url_for("host_room", code=code))


@app.route("/room/<code>")
@teacher_required
def host_room(code):
    s = get_settings()
    db = get_db()
    sess = db.execute(
        "SELECT sess.*, t.title, t.subject, t.questions_json FROM sessions sess JOIN tests t ON t.id = sess.test_id WHERE sess.code = ?",
        (code,),
    ).fetchone()
    if not sess:
        db.close()
        return redirect(url_for("dashboard"))
    total_questions = len(json.loads(sess["questions_json"]))
    players = db.execute("SELECT * FROM participants WHERE code = ? ORDER BY submitted DESC, score DESC, id ASC", (code,)).fetchall()
    db.close()

    answered_count = sum(1 for p in players if p["submitted"])
    not_answered_count = len(players) - answered_count
    join_url = request.host_url.rstrip("/") + url_for("join_page", code=code)
    qr_api_url = "https://api.qrserver.com/v1/create-qr-code/?size=210x210&data=" + quote(join_url)

    body = """
    <div class="card" style="margin-bottom:18px;">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;">
        <div>
          {% if sess['status'] == 'lobby' %}<span class="badge badge-warn">ЛОББИ ОЖИДАНИЯ</span>
          {% elif sess['status'] == 'active' %}<span class="badge badge-live">ТЕСТ ИДЁТ</span>
          {% else %}<span class="badge">ТЕСТ ЗАВЕРШЁН</span>{% endif %}
          <h2 style="margin:8px 0 2px;">{{ sess['title'] }}</h2>
          <div class="muted">Предмет: {{ sess['subject'] }} • Вопросов: {{ total_questions }}</div>
        </div>
        <div>
          {% if sess['status'] == 'lobby' %}
            <form method="post" action="{{ url_for('launch_session_test', code=sess['code']) }}">
              <button class="btn btn-primary" type="submit">▶ Начать тест</button>
            </form>
          {% elif sess['status'] == 'active' %}
            <form method="post" action="{{ url_for('finish_session_test', code=sess['code']) }}">
              <button class="btn btn-danger" type="submit">■ Завершить тест</button>
            </form>
          {% endif %}
        </div>
      </div>
    </div>
    <div class="grid grid-4" style="margin-bottom:18px;">
      <div class="card"><div class="muted">Всего учеников</div><div class="kpi-val" id="statTotal">{{ players|length }}</div></div>
      <div class="card"><div class="muted">Уже ответили</div><div class="kpi-val kpi-ok" id="statAnswered">{{ answered_count }}</div></div>
      <div class="card"><div class="muted">Не ответили / не успели</div><div class="kpi-val kpi-warn" id="statPending">{{ not_answered_count }}</div></div>
      <div class="card"><div class="muted">Вопросов в тесте</div><div class="kpi-val">{{ total_questions }}</div></div>
    </div>
    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin:0 0 8px;">Код и QR для входа</h3>
        <div class="code-big">{{ sess['code'] }}</div>
        <p class="muted" style="text-align:center;">Ссылка: <a href="{{ join_url }}" style="color:var(--accent);text-decoration:underline;">{{ join_url }}</a></p>
        <div style="text-align:center;margin-top:12px;">
          <img src="{{ qr_api_url }}" alt="QR-код" style="border-radius:12px;background:#fff;padding:8px;">
        </div>
      </div>
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <h3 style="margin:0;">Результаты по ученикам</h3>
          <span class="badge">Автообновление 2 сек</span>
        </div>
        <table>
          <thead><tr><th>Ученик</th><th>Отвечено</th><th>Статус</th></tr></thead>
          <tbody id="playersBody">
            {% for p in players %}
              {% set p_tot = p['total'] if p['total'] > 0 else total_questions %}
              {% set pct = ((p['score'] / p_tot) * 100)|round|int if p_tot > 0 else 0 %}
              <tr>
                <td><b>{{ p['nickname'] }}</b></td>
                <td><b>{{ p['score'] }} из {{ p_tot }}</b> <span class="muted">({{ pct }}%)</span></td>
                <td>
                  {% if p['submitted'] %}<span class="badge badge-live">Ответил</span>
                  {% elif sess['status'] == 'lobby' %}<span class="badge badge-warn">В лобби</span>
                  {% elif sess['status'] == 'finished' %}<span class="badge">Не успел</span>
                  {% else %}<span class="badge badge-warn">Отвечает</span>{% endif %}
                </td>
              </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    </div>
    <script>
      const roomStatus = "{{ sess['status'] }}";
      const fallbackTotal = {{ total_questions }};
      function statusBadge(submitted) {
        if (submitted) return '<span class="badge badge-live">Ответил</span>';
        if (roomStatus === "lobby") return '<span class="badge badge-warn">В лобби</span>';
        if (roomStatus === "finished") return '<span class="badge">Не успел</span>';
        return '<span class="badge badge-warn">Отвечает</span>';
      }
      async function refreshRoom() {
        const res = await fetch("/api/room/{{ sess['code'] }}/results");
        if (!res.ok) return;
        const data = await res.json();
        const players = data.players || [];
        const answered = players.filter(p => p.submitted).length;
        document.getElementById("statTotal").textContent = players.length;
        document.getElementById("statAnswered").textContent = answered;
        document.getElementById("statPending").textContent = players.length - answered;
        document.getElementById("playersBody").innerHTML = players.map(p => {
          const tot = p.total > 0 ? p.total : fallbackTotal;
          const pct = tot > 0 ? Math.round((p.score / tot) * 100) : 0;
          return `<tr><td><b>${p.nickname}</b></td><td><b>${p.score} из ${tot}</b> <span class="muted">(${pct}%)</span></td><td>${statusBadge(p.submitted)}</td></tr>`;
        }).join("");
      }
      setInterval(refreshRoom, 2000);
    </script>
    """
    return render_page(body, s=s, title=f"Комната {code}", sess=sess, players=players, total_questions=total_questions, answered_count=answered_count, not_answered_count=not_answered_count, join_url=join_url, qr_api_url=qr_api_url)


@app.route("/api/room/<code>/results")
def api_room_results(code):
    db = get_db()
    sess = db.execute("SELECT status FROM sessions WHERE code = ?", (code,)).fetchone()
    if not sess:
        db.close()
        return jsonify({"error": "not_found"}), 404
    rows = db.execute("SELECT id, nickname, score, total, submitted FROM participants WHERE code = ? ORDER BY submitted DESC, score DESC, id ASC", (code,)).fetchall()
    db.close()
    return jsonify({"status": sess["status"], "players": [dict(r) for r in rows]})


@app.route("/join", methods=["GET", "POST"])
def join_page():
    s = get_settings()
    prefill_code = request.args.get("code", "").strip()
    prefill_name = session.get("student_nickname", "")
    error = None
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        nickname = request.form.get("nickname", "").strip()
        db = get_db()
        sess = db.execute("SELECT * FROM sessions WHERE code = ?", (code,)).fetchone()
        if not sess:
            db.close()
            error = "Комната не найдена."
        elif sess["status"] == "finished":
            db.close()
            error = "Тест уже завершён."
        elif not nickname:
            db.close()
            error = "Введите своё имя."
        else:
            done_cnt = db.execute("SELECT COUNT(*) AS c FROM participants WHERE code = ? AND nickname = ? AND submitted = 1", (code, nickname)).fetchone()["c"]
            if done_cnt >= s["max_attempts"]:
                db.close()
                error = f"Лимит попыток исчерпан ({s['max_attempts']})."
            else:
                cur = db.execute("INSERT INTO participants (code, nickname, score, total, submitted) VALUES (?, ?, 0, 0, 0)", (code, nickname))
                pid = cur.lastrowid
                db.commit()
                db.close()
                session["student_nickname"] = nickname
                return redirect(url_for("lobby_page", code=code, pid=pid))

    body = """
    <div class="card" style="max-width:440px;margin:30px auto;">
      <span class="badge">ВХОД УЧЕНИКА</span>
      <h2 style="margin:10px 0 6px;">Введите имя и код теста</h2>
      <p class="muted">После входа вы попадёте в лобби и будете ждать старта от учителя.</p>
      {% if error %}<div class="alert">{{ error }}</div>{% endif %}
      <form method="post">
        <label>Ваше имя и фамилия</label>
        <input type="text" name="nickname" value="{{ prefill_name }}" required autofocus>
        <label>Код комнаты (6 цифр)</label>
        <input type="text" name="code" value="{{ prefill_code }}" maxlength="6" required>
        <button class="btn btn-primary" style="width:100%;margin-top:16px;" type="submit">Войти в лобби</button>
      </form>
    </div>
    """
    return render_page(body, s=s, title="Вход ученика", prefill_code=prefill_code, prefill_name=prefill_name, error=error)


@app.route("/lobby/<code>/<int:pid>")
def lobby_page(code, pid):
    s = get_settings()
    db = get_db()
    sess = db.execute("SELECT sess.*, t.title FROM sessions sess JOIN tests t ON t.id = sess.test_id WHERE sess.code = ?", (code,)).fetchone()
    p = db.execute("SELECT * FROM participants WHERE id = ? AND code = ?", (pid, code)).fetchone()
    if not sess or not p:
        db.close()
        return redirect(url_for("join_page"))
    if sess["status"] == "active":
        db.close()
        return redirect(url_for("take_test", code=code, pid=pid))
    if sess["status"] == "finished":
        db.close()
        return redirect(url_for("result_page", code=code, pid=pid))
    players = db.execute("SELECT nickname FROM participants WHERE code = ? ORDER BY id ASC", (code,)).fetchall()
    db.close()

    body = """
    <div class="card" style="max-width:620px;margin:28px auto;text-align:center;">
      <span class="badge badge-warn">ЛОББИ ОЖИДАНИЯ</span>
      <h2 style="margin:10px 0 4px;">{{ sess['title'] }}</h2>
      <div class="muted">Вы: <b>{{ p['nickname'] }}</b> • Код: <b>{{ sess['code'] }}</b></div>
      <div class="alert" style="margin-top:18px;">Ждите, пока учитель нажмёт <b>«Начать тест»</b>.</div>
      <div style="text-align:left;margin-top:18px;">
        <div class="muted" style="margin-bottom:8px;">В лобби (<span id="lobbyCount">{{ players|length }}</span>):</div>
        <div id="lobbyList" style="display:flex;flex-wrap:wrap;gap:8px;">
          {% for pl in players %}<span class="lobby-chip">👤 {{ pl['nickname'] }}</span>{% endfor %}
        </div>
      </div>
    </div>
    <script>
      const playUrl = "{{ url_for('take_test', code=sess['code'], pid=p['id']) }}";
      const resultUrl = "{{ url_for('result_page', code=sess['code'], pid=p['id']) }}";
      setInterval(async () => {
        const res = await fetch("/api/room/{{ sess['code'] }}/results");
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === "active") window.location.href = playUrl;
        else if (data.status === "finished") window.location.href = resultUrl;
        else {
          const list = data.players || [];
          document.getElementById("lobbyCount").textContent = list.length;
          document.getElementById("lobbyList").innerHTML = list.map(x => `<span class="lobby-chip">👤 ${x.nickname}</span>`).join("");
        }
      }, 1500);
    </script>
    """
    return render_page(body, s=s, title="Лобби", sess=sess, p=p, players=players)


@app.route("/play/<code>/<int:pid>", methods=["GET", "POST"])
def take_test(code, pid):
    s = get_settings()
    db = get_db()
    sess = db.execute("SELECT sess.*, t.title, t.questions_json FROM sessions sess JOIN tests t ON t.id = sess.test_id WHERE sess.code = ?", (code,)).fetchone()
    p = db.execute("SELECT * FROM participants WHERE id = ? AND code = ?", (pid, code)).fetchone()
    if not sess or not p:
        db.close()
        return redirect(url_for("join_page"))
    if sess["status"] == "lobby" and request.method == "GET":
        db.close()
        return redirect(url_for("lobby_page", code=code, pid=pid))
    if p["submitted"] or sess["status"] == "finished":
        db.close()
        return redirect(url_for("result_page", code=code, pid=pid))

    raw_q = json.loads(sess["questions_json"])
    questions = []
    for idx, q in enumerate(raw_q):
        items = list(q["options"].items())
        if s["shuffle_options"]:
            random.Random(f"{pid}-{idx}").shuffle(items)
        questions.append({"orig_idx": idx, "question": q["question"], "options": items, "correct": q["correct"]})
    if s["shuffle_questions"]:
        random.Random(pid).shuffle(questions)

    if request.method == "POST":
        score = 0
        answers = {}
        for q in questions:
            chosen = request.form.get(f"q_{q['orig_idx']}", "")
            answers[str(q["orig_idx"])] = chosen
            if chosen == q["correct"]:
                score += 1
        db.execute(
            "UPDATE participants SET score = ?, total = ?, submitted = 1, answers_json = ? WHERE id = ?",
            (score, len(questions), json.dumps(answers, ensure_ascii=False), pid),
        )
        db.commit()
        db.close()
        return redirect(url_for("result_page", code=code, pid=pid))

    db.close()
    total_seconds = max(10, len(questions) * int(s["time_per_question"]))

    body = """
    <div class="card">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
        <div>
          <span class="badge badge-live">{{ p['nickname'] }}</span>
          <h2 style="margin:8px 0 0;">{{ sess['title'] }}</h2>
        </div>
        <div class="badge" style="font-size:15px;padding:8px 14px;">⏱ <span id="timer">{{ total_seconds }}</span> сек</div>
      </div>
      <form method="post" id="quizForm">
        {% for q in questions %}
          <div class="q-block">
            <b>Вопрос {{ loop.index }}. {{ q['question'] }}</b>
            <div style="margin-top:10px;display:grid;gap:8px;">
              {% for letter, text in q['options'] %}
                <label class="check-row" style="margin-top:0;">
                  <input type="radio" name="q_{{ q['orig_idx'] }}" value="{{ letter }}">
                  <span><b>{{ letter }}.</b> {{ text }}</span>
                </label>
              {% endfor %}
            </div>
          </div>
        {% endfor %}
        <button class="btn btn-primary" style="margin-top:18px;width:100%;" type="submit">Отправить ответы</button>
      </form>
    </div>
    <script>
      let left = {{ total_seconds }};
      const autoSubmit = {{ 'true' if s['auto_submit'] else 'false' }};
      const iv = setInterval(() => {
        left -= 1;
        document.getElementById("timer").textContent = Math.max(0, left);
        if (left <= 0) { clearInterval(iv); if (autoSubmit) document.getElementById("quizForm").submit(); }
      }, 1000);
    </script>
    """
    return render_page(body, s=s, title=sess["title"], sess=sess, p=p, questions=questions, total_seconds=total_seconds)


@app.route("/result/<code>/<int:pid>")
def result_page(code, pid):
    s = get_settings()
    db = get_db()
    sess = db.execute("SELECT sess.*, t.title, t.questions_json FROM sessions sess JOIN tests t ON t.id = sess.test_id WHERE sess.code = ?", (code,)).fetchone()
    p = db.execute("SELECT * FROM participants WHERE id = ? AND code = ?", (pid, code)).fetchone()
    db.close()
    if not sess or not p:
        return redirect(url_for("join_page"))

    questions = json.loads(sess["questions_json"])
    total = p["total"] if p["total"] > 0 else len(questions)
    answers = json.loads(p["answers_json"] or "{}")
    percent = round((p["score"] / total) * 100) if total else 0
    passed = percent >= int(s["passing_score"])

    body = """
    <div class="card" style="max-width:640px;margin:24px auto;">
      <span class="badge {% if passed %}badge-live{% else %}badge-warn{% endif %}">
        {% if s['show_grade'] %}{{ 'ЗАЧЁТ' if passed else 'НЕЗАЧЁТ' }}{% else %}РЕЗУЛЬТАТ{% endif %}
      </span>
      <h2 style="margin:10px 0 4px;">{{ p['nickname'] }} — {{ p['score'] }} из {{ total }}{% if s['show_grade'] %} ({{ percent }}%){% endif %}</h2>
      <div class="muted">{{ sess['title'] }}</div>
      {% if s['show_correct_answers'] %}
        <div style="margin-top:16px;">
          {% for q in questions %}
            {% set chosen = answers.get(loop.index0|string, '—') %}
            <div class="q-block">
              <b>{{ loop.index }}. {{ q['question'] }}</b>
              <div class="muted" style="margin-top:6px;">Ваш ответ: <b>{{ chosen }}</b> • Правильный: <b style="color:var(--ok);">{{ q['correct'] }}</b></div>
            </div>
          {% endfor %}
        </div>
      {% endif %}
      <a class="btn btn-primary" style="margin-top:16px;" href="{{ url_for('join_page') }}">На вход</a>
    </div>
    """
    return render_page(body, s=s, title="Результат", sess=sess, p=p, questions=questions, answers=answers, total=total, percent=percent, passed=passed)


@app.route("/settings", methods=["GET", "POST"])
@teacher_required
def settings_page():
    s = get_settings()
    saved = False
    if request.method == "POST":
        db = get_db()
        db.execute(
            """
            UPDATE settings SET theme_mode = ?, time_per_question = ?, max_attempts = ?,
                passing_score = ?, shuffle_questions = ?, shuffle_options = ?,
                show_correct_answers = ?, show_grade = ?, auto_submit = ?
            WHERE id = 1
            """,
            (
                request.form.get("theme_mode", "crimson-dark"),
                max(5, int(request.form.get("time_per_question", 30) or 30)),
                max(1, int(request.form.get("max_attempts", 1) or 1)),
                min(100, max(1, int(request.form.get("passing_score", 60) or 60))),
                1 if request.form.get("shuffle_questions") else 0,
                1 if request.form.get("shuffle_options") else 0,
                1 if request.form.get("show_correct_answers") else 0,
                1 if request.form.get("show_grade") else 0,
                1 if request.form.get("auto_submit") else 0,
            ),
        )
        db.commit()
        db.close()
        s = get_settings()
        saved = True

    body = """
    <div class="card" style="max-width:680px;margin:0 auto;">
      <span class="badge">НАСТРОЙКИ УЧИТЕЛЯ</span>
      <h2 style="margin:8px 0 6px;">Параметры теста и темы</h2>
      {% if saved %}<div class="alert">Сохранено.</div>{% endif %}
      <form method="post">
        <div class="grid grid-2">
          <div>
            <label>Тема</label>
            <select name="theme_mode">
              <option value="crimson-dark" {% if s.theme_mode == 'crimson-dark' %}selected{% endif %}>Красно-тёмная</option>
              <option value="obsidian" {% if s.theme_mode == 'obsidian' %}selected{% endif %}>Графитовая</option>
              <option value="light-crimson" {% if s.theme_mode == 'light-crimson' %}selected{% endif %}>Светлая</option>
            </select>
          </div>
          <div><label>Проходной балл (%)</label><input type="number" name="passing_score" value="{{ s.passing_score }}" min="1" max="100"></div>
        </div>
        <div class="grid grid-2">
          <div><label>Секунд на вопрос</label><input type="number" name="time_per_question" value="{{ s.time_per_question }}" min="5" max="600"></div>
          <div><label>Максимум попыток</label><input type="number" name="max_attempts" value="{{ s.max_attempts }}" min="1" max="20"></div>
        </div>
        <label class="check-row"><input type="checkbox" name="shuffle_questions" {% if s.shuffle_questions %}checked{% endif %}> Перемешивать вопросы</label>
        <label class="check-row"><input type="checkbox" name="shuffle_options" {% if s.shuffle_options %}checked{% endif %}> Перемешивать варианты A–D</label>
        <label class="check-row"><input type="checkbox" name="show_correct_answers" {% if s.show_correct_answers %}checked{% endif %}> Показывать правильные ответы</label>
        <label class="check-row"><input type="checkbox" name="show_grade" {% if s.show_grade %}checked{% endif %}> Показывать процент и зачёт/незачёт</label>
        <label class="check-row"><input type="checkbox" name="auto_submit" {% if s.auto_submit %}checked{% endif %}> Автоотправка по таймеру</label>
        <button class="btn btn-primary" style="margin-top:18px;" type="submit">Сохранить настройки</button>
      </form>
    </div>
    """
    return render_page(body, s=s, title="Настройки учителя", saved=saved)


@app.template_filter("fromjson")
def fromjson_filter(value):
    return json.loads(value)


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
