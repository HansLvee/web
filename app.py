from flask import Flask, render_template, redirect, url_for, make_response, request
from flask_socketio import SocketIO, emit
from pathlib import Path
from functools import wraps
import traceback, logging, os, json, random

app = Flask(__name__)
app.config['SECRET_KEY'] = 'my_secret'
socketio = SocketIO(app,
                    cors_allowed_origins="*",
                    logger=True,
                    engineio_logger=True)
logging.basicConfig(level=logging.DEBUG)

# ==================== i18n (JSON + cookie) ====================
SUPPORTED_LANGS = ("en-US", "zh-CN", "ja-JP", "ru-RU")
DEFAULT_LANG = "en-US"
_TRANSLATIONS_CACHE = {}
_PAGE_CACHE = {}
_TIMETABLE_CACHE = {}

LOAD_LIST = {"bookmarks": "data/bookmarks.json",
             "about": "data/pages/about.json",
             "translations": "translations",
             "timetable": "instance/timetable.json"}

# ==================== auth ====================
ACCESS_CODE = "password"
AUTH_COOKIE_NAME = "auth"
AUTH_COOKIE_VALUE = "1"
AUTH_COOKIE_MAX_AGE = 60 * 60 * 24 * 7  # 7 days

def is_logged_in():
    return request.cookies.get(AUTH_COOKIE_NAME) == AUTH_COOKIE_VALUE

def login_required(view_func):
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        if not is_logged_in():
            next_url = request.path
            if request.query_string:
                next_url = f"{next_url}?{request.query_string.decode('utf-8', errors='ignore')}"
            return redirect(url_for("login", next=next_url))
        return view_func(*args, **kwargs)
    return wrapper

# ==================== data load ====================
def load_translations():
    base_dir = Path(__file__).resolve().parent
    translations_dir = base_dir / "translations"

    cache = {}
    for lang in SUPPORTED_LANGS:
        p = translations_dir / f"{lang}.json"
        if p.exists():
            with p.open("r", encoding="utf-8") as f:
                cache[lang] = json.load(f)
        else:
            cache[lang] = {}
    return cache

# load json data: bookmarks, about page
def load_data(rel_path: str):
    base_dir = Path(__file__).resolve().parent
    p = base_dir / rel_path
    if p.exists():
        with p.open("r", encoding="utf-8") as f:
            return json.load(f)
    return {}

# load about page content in every request
def get_about_content():
    if "about" not in _PAGE_CACHE:
        _PAGE_CACHE["about"] = load_data(LOAD_LIST["about"])

    data = _PAGE_CACHE["about"]
    lang = get_lang()
    return data.get(lang) or data.get(DEFAULT_LANG) or {"title": "About", "paragraphs": []}

def get_timetable():
    if "timetable" not in _TIMETABLE_CACHE:
        _TIMETABLE_CACHE["timetable"] = load_data(LOAD_LIST["timetable"])
    return _TIMETABLE_CACHE["timetable"]

_TRANSLATIONS_CACHE = load_translations()
_BOOKMARKS_CACHE = load_data(LOAD_LIST["bookmarks"])

# ==================== lang port ====================
def get_lang():
    lang = request.cookies.get("lang", DEFAULT_LANG)
    if lang not in SUPPORTED_LANGS:
        lang = DEFAULT_LANG
    return lang

def _get_nested(d, key):
    # read nested keys like 'nav.home' from dict
    cur = d
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur

def t(key: str) -> str:
    """
    Translation lookup with fallback:
    1) current lang
    2) DEFAULT_LANG
    3) key itself (to expose missing translations)
    """
    lang = get_lang()
    cur = _get_nested(_TRANSLATIONS_CACHE.get(lang, {}), key)
    if cur is not None:
        return str(cur)

    fallback = _get_nested(_TRANSLATIONS_CACHE.get(DEFAULT_LANG, {}), key)
    if fallback is not None:
        return str(fallback)

    return key

@app.context_processor
def inject_i18n():
    # make lang and t() available in all templates
    return {
        "lang": get_lang(),
        "t": t,
        "supported_langs": SUPPORTED_LANGS,
    }

@app.route("/set-language")
def set_language():
    """
    Set language cookie and redirect back.
    Usage: /set-language?lang=en-US&next=/home
    """
    lang = request.args.get("lang", DEFAULT_LANG)
    if lang not in SUPPORTED_LANGS:
        lang = DEFAULT_LANG

    next_url = request.args.get("next")
    if not next_url:
        next_url = url_for("home")

    resp = make_response(redirect(next_url))
    resp.set_cookie("lang", lang, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return resp

#================ navbor ===============
@app.route('/')
def index():
    return redirect(url_for('home'))

@app.route('/home')
def home():
    categories = _BOOKMARKS_CACHE.get("categories", [])
    return render_template('home.html', title=t("title.home"), categories=categories)

@app.route('/chat')
@login_required
def chat():
    random_nickname = f"{t('chat.user')}{random.randint(100, 999)}"
    return render_template('chat.html', title=t("title.chat"), random_nickname=random_nickname)

@app.route('/schedule')
@login_required
def schedule():
    timetable = get_timetable()
    translated = json.loads(json.dumps(timetable))
    translated_courses = translated.get("courses", {})

    for cid, c in translated_courses.items():
        if not isinstance(c, dict):
            continue
        name_key = c.get("name")
        teacher_key = c.get("teacher")
        location_key = c.get("location")

        c["nameText"] = t(name_key) if isinstance(name_key, str) else str(name_key)
        c["teacherText"] = t(teacher_key) if isinstance(teacher_key, str) else str(teacher_key)
        c["locationText"] = t(location_key) if isinstance(location_key, str) else str(location_key)
    return render_template('schedule.html', title=t("title.schedule"), timetable=translated)

@app.route('/test')
def test():
    return render_template('test.html', title=t("title.test"))

@app.route('/log')
def log():
    return render_template('log.html', title=t("title.log"))

@app.route('/about')
def about():
    about_content = get_about_content()
    return render_template('about.html', title=t("title.about"), about_content=about_content)

@app.route('/login', methods=['GET', 'POST'])
def login():
    next_url = request.args.get("next") or url_for("home")

    if request.method == 'POST':
        code = (request.form.get("code") or "").strip()
        if code == ACCESS_CODE:
            resp = make_response(redirect(next_url))
            resp.set_cookie(AUTH_COOKIE_NAME, AUTH_COOKIE_VALUE,
                            max_age=AUTH_COOKIE_MAX_AGE,
                            samesite="Lax")
            return resp
        # fail
        return render_template('login.html', title=t("title.login"),
                               error="Invalid code", next_url=next_url), 401

    return render_template('login.html', title=t("title.login"), error="", next_url=next_url)

#=============== chat port ===============
@socketio.on('send_message')
def handle_send_msg(data):
    username = data.get('username', t('chat.anonymous'))
    message = data.get('message', '')
    if message.strip():
        emit('receive_message', {
            'username': username,
            'message': message
        }, broadcast=True)

@app.errorhandler(Exception)
def handle_exception(e):
    traceback.print_exc()
    return "Internal Server Error (see console traceback)", 500

if __name__ == '__main__':
    print("DEBUG:", app.debug, "FLASK_DEBUG:", os.getenv("FLASK_DEBUG"))
    socketio.run(app, host='127.0.0.1', port=5000, debug=True, use_reloader=False, allow_unsafe_werkzeug=True)