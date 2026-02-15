import os
import random
import secrets
import time
import json
import re
from hashlib import sha256
from functools import wraps
from urllib.parse import urlparse

from flask import Flask, jsonify, redirect, request, send_file, send_from_directory, session, url_for, Response
import mimetypes
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename, safe_join

# configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
TRASH_FOLDER = os.path.join(UPLOAD_FOLDER, '.trash')
ALLOWED_EXTENSIONS = {'pdf', 'docx'}  # only allow PDFs and DOCX uploads
CLASS_CATEGORIES = {'class9', 'class10', 'class11', 'class12'}
SUBJECT_SLOTS = {'subject1', 'subject2', 'subject3', 'subject4'}
MAX_FILES_PER_SUBJECT = 4
SUBJECT_NAMES_FILE = os.path.join(BASE_DIR, 'subject_names.json')

ADMIN_USER = os.environ.get('ADMIN_USER', 'Admin').strip()
ADMIN_PASS = os.environ.get('ADMIN_PASS', '')
ADMIN_PASS_HASH = os.environ.get('ADMIN_PASS_HASH', '').strip()
SECRET_KEY = os.environ.get('SECRET_KEY', '')
APP_ENV = (os.environ.get('APP_ENV') or os.environ.get('FLASK_ENV') or '').strip().lower()
REQUIRE_SECURE_CONFIG = os.environ.get('REQUIRE_SECURE_CONFIG', '0').strip() == '1'

TRASH_RETENTION_DAYS = int(os.environ.get('TRASH_RETENTION_DAYS', '7'))
SESSION_TTL_MINUTES = int(os.environ.get('SESSION_TTL_MINUTES', '60'))
LOGIN_WINDOW_SECONDS = int(os.environ.get('LOGIN_WINDOW_SECONDS', '300'))
LOGIN_MAX_ATTEMPTS = int(os.environ.get('LOGIN_MAX_ATTEMPTS', '5'))
LOGIN_LOCKOUT_SECONDS = int(os.environ.get('LOGIN_LOCKOUT_SECONDS', '900'))
MAX_UPLOAD_MB = int(os.environ.get('MAX_UPLOAD_MB', '200'))
SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', '0').strip() == '1'
UPLOAD_UNLOCK_TTL_SECONDS = int(os.environ.get('UPLOAD_UNLOCK_TTL_SECONDS', '900'))
UPLOAD_UNLOCK_WINDOW_SECONDS = int(os.environ.get('UPLOAD_UNLOCK_WINDOW_SECONDS', '300'))
UPLOAD_UNLOCK_MAX_ATTEMPTS = int(os.environ.get('UPLOAD_UNLOCK_MAX_ATTEMPTS', '5'))
UPLOAD_UNLOCK_LOCKOUT_SECONDS = int(os.environ.get('UPLOAD_UNLOCK_LOCKOUT_SECONDS', '900'))
SESSION_BIND_USER_AGENT = os.environ.get('SESSION_BIND_USER_AGENT', '1').strip() == '1'
ADMIN_PATH = os.environ.get('ADMIN_PATH', '/myadmin').strip() or '/myadmin'
LOGIN_PATH = os.environ.get('LOGIN_PATH', '/mylogin').strip() or '/mylogin'
TRUSTED_ORIGINS = [o.strip().lower() for o in os.environ.get('TRUSTED_ORIGINS', '').split(',') if o.strip()]
API_BASE = os.environ.get('API_BASE', '').strip()

DEFAULT_SECRET_KEY = 'dev-only-secret-change-me'
DEFAULT_ADMIN_PASS = 'AdminuserKankai'
LOCAL_SECRET_FILE = os.path.join(BASE_DIR, '.secret_key')
LOCAL_ADMIN_PASS_FILE = os.path.join(BASE_DIR, '.admin_pass')
LOCAL_ADMIN_USER_FILE = os.path.join(BASE_DIR, '.admin_user')
LOCAL_UPLOAD_UNLOCK_PASS_FILE = os.path.join(BASE_DIR, '.upload_unlock_pass')


def _sanitize_public_path(value, default_path):
    raw = (value or default_path or '').strip()
    if not raw:
        raw = default_path
    if not raw.startswith('/'):
        raw = '/' + raw
    raw = raw.split('?', 1)[0].split('#', 1)[0]
    raw = re.sub(r'/+', '/', raw).rstrip('/')
    if not raw:
        raw = '/'
    if not re.fullmatch(r'/[A-Za-z0-9/_-]*', raw):
        return default_path
    return raw


def _is_path_or_subpath(path, base):
    if not base:
        return False
    return path == base or path.startswith(base + '/')


ADMIN_PATH = _sanitize_public_path(ADMIN_PATH, '/myadmin')
LOGIN_PATH = _sanitize_public_path(LOGIN_PATH, '/mylogin')
if ADMIN_PATH == LOGIN_PATH:
    raise RuntimeError('ADMIN_PATH and LOGIN_PATH must be different')


def _load_or_create_local_secret():
    try:
        if os.path.isfile(LOCAL_SECRET_FILE):
            existing = open(LOCAL_SECRET_FILE, 'r', encoding='utf-8').read().strip()
            if existing:
                return existing
        generated = secrets.token_urlsafe(48)
        with open(LOCAL_SECRET_FILE, 'w', encoding='utf-8') as f:
            f.write(generated)
        return generated
    except Exception:
        # Last-resort fallback to keep app booting in restricted environments.
        return DEFAULT_SECRET_KEY


def _load_or_create_local_admin_pass():
    try:
        if os.path.isfile(LOCAL_ADMIN_PASS_FILE):
            existing = open(LOCAL_ADMIN_PASS_FILE, 'r', encoding='utf-8').read().strip()
            if existing:
                return existing
        generated = secrets.token_urlsafe(16)
        with open(LOCAL_ADMIN_PASS_FILE, 'w', encoding='utf-8') as f:
            f.write(generated)
        return generated
    except Exception:
        # Last-resort fallback to keep app booting in restricted environments.
        return DEFAULT_ADMIN_PASS


def _load_or_create_local_admin_user():
    try:
        if os.path.isfile(LOCAL_ADMIN_USER_FILE):
            existing = open(LOCAL_ADMIN_USER_FILE, 'r', encoding='utf-8').read().strip()
            if existing:
                return existing
        with open(LOCAL_ADMIN_USER_FILE, 'w', encoding='utf-8') as f:
            f.write('Admin')
        return 'Admin'
    except Exception:
        return 'Admin'


def _load_or_create_local_unlock_pass(default_value):
    try:
        if os.path.isfile(LOCAL_UPLOAD_UNLOCK_PASS_FILE):
            existing = open(LOCAL_UPLOAD_UNLOCK_PASS_FILE, 'r', encoding='utf-8').read().strip()
            if existing:
                return existing
        with open(LOCAL_UPLOAD_UNLOCK_PASS_FILE, 'w', encoding='utf-8') as f:
            f.write(default_value)
        return default_value
    except Exception:
        return default_value


def _save_text_file(path, value):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write((value or '').strip())
        return True
    except Exception:
        return False

if not SECRET_KEY:
    # Auto-persist a strong local key when env var is not provided.
    SECRET_KEY = _load_or_create_local_secret()

if 'ADMIN_USER' not in os.environ:
    ADMIN_USER = _load_or_create_local_admin_user()

if not ADMIN_PASS and not ADMIN_PASS_HASH:
    # Auto-persist a strong local admin password when env vars are not provided.
    ADMIN_PASS = _load_or_create_local_admin_pass()

UPLOAD_UNLOCK_PASS = (os.environ.get('UPLOAD_UNLOCK_PASS') or '').strip()
if not UPLOAD_UNLOCK_PASS:
    # Keep unlock password editable independently from login password.
    default_unlock_seed = ADMIN_PASS or _load_or_create_local_admin_pass()
    UPLOAD_UNLOCK_PASS = _load_or_create_local_unlock_pass(default_unlock_seed)


def _validate_runtime_config():
    production_mode = APP_ENV in {'prod', 'production'} or REQUIRE_SECURE_CONFIG
    if not production_mode:
        return

    problems = []
    if SECRET_KEY == DEFAULT_SECRET_KEY:
        problems.append('SECRET_KEY must be set to a strong random value in production')
    if not ADMIN_PASS_HASH and ADMIN_PASS == DEFAULT_ADMIN_PASS:
        problems.append('Set ADMIN_PASS or ADMIN_PASS_HASH in production')
    if not SESSION_COOKIE_SECURE:
        problems.append('Set SESSION_COOKIE_SECURE=1 in production')

    if problems:
        joined = '; '.join(problems)
        raise RuntimeError(f'Unsafe production config: {joined}')


_validate_runtime_config()

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(TRASH_FOLDER, exist_ok=True)

app = Flask(__name__, static_folder='.', static_url_path='')
app.secret_key = SECRET_KEY
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=SESSION_COOKIE_SECURE,
    SESSION_COOKIE_NAME='cls11_session',
    PERMANENT_SESSION_LIFETIME=SESSION_TTL_MINUTES * 60,
    MAX_CONTENT_LENGTH=MAX_UPLOAD_MB * 1024 * 1024,
)

QUOTES = [
    'Small daily improvements are the key to long-term success.',
    'Learn a little every day - progress compounds.',
    "Practice beats talent when talent doesn't practice.",
    'Ask questions, then build something to answer them.',
    'The best time to start was yesterday. The next best time is now.',
    'Focus on what you can control and iterate quickly.',
    'Study smart, not just hard.',
    'Consistency beats intensity when exams are near.',
    'One chapter a day is still progress.',
    'Your future self will thank you for today''s effort.',
    'Do not compare your page 1 to someone else''s page 100.',
    'The more you revise, the less you panic.',
    'Start now. Perfect timing never comes.',
    'Discipline is choosing what you want most over what you want now.',
    'Questions are signs of learning, not weakness.',
    'A focused hour beats five distracted hours.',
    'Notes are not decoration - they are memory tools.',
    'Sleep is part of studying, not a break from it.',
    'Read, recall, repeat.',
    'If it feels difficult, you are growing.',
    'Small steps every day build big results.',
    'Revision turns confusion into confidence.',
    'Effort today becomes marks tomorrow.',
    'Learn the concept, then solve the problem.',
    'You do not need motivation to begin. Begin, and motivation follows.',
    'Every solved question is one less fear in the exam hall.',
    'Progress is not always visible, but it is always valuable.',
    'Stay curious. Curiosity makes learning easier.',
    'Break big goals into daily tasks.',
    'Doubt kills more dreams than failure ever will.',
    'Finish what you start, then improve it.',
    'Keep your basics strong and advanced topics become easier.',
    'Your speed grows when your fundamentals are clear.',
    'Mistakes are practice in disguise.',
    'Do the hard topic first while your energy is high.',
    'One focused session can change your whole week.',
    'When you feel like quitting, revise one more page.',
    'Learning is a marathon, not a sprint.',
    'Be proud of every honest effort.',
    'Success in exams is built in ordinary days.',
    'Strong habits create strong results.',
    'Plan your day before your day plans you.',
    'Read actively: underline, summarize, teach.',
    'Teach a topic to remember it longer.',
    'Confidence comes from preparation.',
    'Keep going. Slow progress is still progress.',
    'Your only competition is yesterday''s you.',
    'Turn pressure into preparation.',
    'Stay calm, stay steady, stay consistent.',
    'A clear mind learns faster.',
    'Learning never wastes your time.',
]

# In-memory login attempt tracker (IP-based)
_failed_logins = {}
_failed_unlocks = {}


def _default_subject_names():
    defaults = {}
    for cls in sorted(CLASS_CATEGORIES):
        defaults[cls] = {sub: f'Subject {i + 1}' for i, sub in enumerate(sorted(SUBJECT_SLOTS))}
    return defaults


def _load_subject_names():
    defaults = _default_subject_names()
    if not os.path.isfile(SUBJECT_NAMES_FILE):
        return defaults
    try:
        with open(SUBJECT_NAMES_FILE, 'r', encoding='utf-8') as f:
            raw = json.load(f)
    except Exception:
        return defaults

    out = defaults
    if not isinstance(raw, dict):
        return out
    for cls in out.keys():
        cls_data = raw.get(cls, {})
        if not isinstance(cls_data, dict):
            continue
        for sub in out[cls].keys():
            val = cls_data.get(sub)
            if isinstance(val, str):
                text = val.strip()
                if text:
                    out[cls][sub] = text[:60]
    return out


def _save_subject_names(data):
    try:
        with open(SUBJECT_NAMES_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=True, indent=2)
        return True
    except Exception:
        return False


def _now():
    return int(time.time())


def _client_ip():
    fwd = request.headers.get('X-Forwarded-For', '').strip()
    if fwd:
        return fwd.split(',')[0].strip()
    return request.remote_addr or 'unknown'


def _prune_attempts(ip, now_ts):
    data = _failed_logins.get(ip)
    if not data:
        return
    attempts = [ts for ts in data.get('attempts', []) if now_ts - ts <= LOGIN_WINDOW_SECONDS]
    lock_until = data.get('lock_until', 0)
    if not attempts and lock_until <= now_ts:
        _failed_logins.pop(ip, None)
        return
    data['attempts'] = attempts
    data['lock_until'] = lock_until
    _failed_logins[ip] = data


def _is_locked(ip, now_ts):
    _prune_attempts(ip, now_ts)
    data = _failed_logins.get(ip, {})
    lock_until = data.get('lock_until', 0)
    if lock_until > now_ts:
        return True, lock_until - now_ts
    return False, 0


def _record_failed_attempt(ip, now_ts):
    _prune_attempts(ip, now_ts)
    data = _failed_logins.setdefault(ip, {'attempts': [], 'lock_until': 0})
    data['attempts'].append(now_ts)
    data['attempts'] = [ts for ts in data['attempts'] if now_ts - ts <= LOGIN_WINDOW_SECONDS]
    if len(data['attempts']) >= LOGIN_MAX_ATTEMPTS:
        data['lock_until'] = now_ts + LOGIN_LOCKOUT_SECONDS


def _clear_failed_attempts(ip):
    _failed_logins.pop(ip, None)


def _prune_unlock_attempts(ip, now_ts):
    data = _failed_unlocks.get(ip)
    if not data:
        return
    attempts = [ts for ts in data.get('attempts', []) if now_ts - ts <= UPLOAD_UNLOCK_WINDOW_SECONDS]
    lock_until = data.get('lock_until', 0)
    if not attempts and lock_until <= now_ts:
        _failed_unlocks.pop(ip, None)
        return
    data['attempts'] = attempts
    data['lock_until'] = lock_until
    _failed_unlocks[ip] = data


def _is_unlock_locked(ip, now_ts):
    _prune_unlock_attempts(ip, now_ts)
    data = _failed_unlocks.get(ip, {})
    lock_until = data.get('lock_until', 0)
    if lock_until > now_ts:
        return True, lock_until - now_ts
    return False, 0


def _record_unlock_failure(ip, now_ts):
    _prune_unlock_attempts(ip, now_ts)
    data = _failed_unlocks.setdefault(ip, {'attempts': [], 'lock_until': 0})
    data['attempts'].append(now_ts)
    data['attempts'] = [ts for ts in data['attempts'] if now_ts - ts <= UPLOAD_UNLOCK_WINDOW_SECONDS]
    if len(data['attempts']) >= UPLOAD_UNLOCK_MAX_ATTEMPTS:
        data['lock_until'] = now_ts + UPLOAD_UNLOCK_LOCKOUT_SECONDS


def _clear_unlock_failures(ip):
    _failed_unlocks.pop(ip, None)


def _verify_admin_password(password):
    if ADMIN_PASS_HASH:
        return check_password_hash(ADMIN_PASS_HASH, password)
    return secrets.compare_digest(password, ADMIN_PASS)


def _verify_unlock_password(password):
    # Allow unlock with either dedicated unlock password or admin login password.
    # This keeps upload unlock usable when local credentials are reset independently.
    return secrets.compare_digest(password, UPLOAD_UNLOCK_PASS) or _verify_admin_password(password)


def _session_fingerprint():
    ua = (request.headers.get('User-Agent') or '').strip()
    if not ua:
        return ''
    return sha256(ua.encode('utf-8')).hexdigest()


def _upload_unlocked():
    until_ts = int(session.get('upload_unlocked_until', 0) or 0)
    return until_ts > _now()


def _ensure_admin_session():
    if not session.get('admin'):
        return jsonify({'ok': False, 'error': 'Unauthorized'}), 401
    return None


def _request_token():
    token = request.headers.get('X-CSRF-Token', '').strip()
    if token:
        return token

    form_token = request.form.get('csrf_token', '').strip()
    if form_token:
        return form_token

    data = request.get_json(silent=True) or {}
    return (data.get('csrf_token') or '').strip()


def _ensure_csrf():
    expected = session.get('csrf_token', '')
    provided = _request_token()
    if not expected or not provided:
        return jsonify({'ok': False, 'error': 'CSRF token missing'}), 403
    if not secrets.compare_digest(expected, provided):
        return jsonify({'ok': False, 'error': 'Invalid CSRF token'}), 403
    return None


def _is_same_origin_request():
    origin = (request.headers.get('Origin') or '').strip().lower()
    referer = (request.headers.get('Referer') or '').strip().lower()
    host_origin = request.host_url.rstrip('/').lower()

    allowed = {host_origin}
    allowed.update(TRUSTED_ORIGINS)

    if origin:
        return origin in allowed
    if referer:
        parsed = urlparse(referer)
        ref_origin = f'{parsed.scheme}://{parsed.netloc}'.lower().rstrip('/')
        return ref_origin in allowed
    # Non-browser clients might not send either header.
    return True


def _safe_upload_abspath(relpath):
    if not relpath:
        return None
    pieces = [p for p in relpath.replace('\\', '/').split('/') if p]
    if not pieces:
        return None
    if any(p in ('.', '..') for p in pieces):
        return None
    if any(p.startswith('.') for p in pieces):
        return None

    safe_pieces = [secure_filename(p) for p in pieces]
    if any(not p for p in safe_pieces):
        return None

    joined = safe_join(UPLOAD_FOLDER, *safe_pieces)
    if not joined:
        return None

    abs_path = os.path.abspath(joined)
    upload_abs = os.path.abspath(UPLOAD_FOLDER)
    trash_abs = os.path.abspath(TRASH_FOLDER)
    try:
        if os.path.commonpath([abs_path, upload_abs]) != upload_abs:
            return None
        if os.path.commonpath([abs_path, trash_abs]) == trash_abs:
            return None
    except ValueError:
        return None
    return abs_path


def allowed_file(filename):
    if not filename:
        return False
    if ALLOWED_EXTENSIONS is None:
        return True
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def _category_file_count(category):
    safe_cat = secure_filename(category or '') or 'general'
    folder = os.path.join(UPLOAD_FOLDER, safe_cat)
    if not os.path.isdir(folder):
        return 0
    count = 0
    for name in os.listdir(folder):
        if os.path.isfile(os.path.join(folder, name)):
            count += 1
    return count


def _is_class_subject_category(category):
    safe_cat = secure_filename(category or '') or ''
    if '_' not in safe_cat:
        return False
    cls, subject = safe_cat.split('_', 1)
    return cls in CLASS_CATEGORIES and subject in SUBJECT_SLOTS


@app.before_request
def _set_permanent_session():
    session.permanent = True
    if request.path.startswith('/api/') and request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
        if not _is_same_origin_request():
            return jsonify({'ok': False, 'error': 'Blocked cross-origin request'}), 403

    if session.get('admin') and SESSION_BIND_USER_AGENT:
        expected_fp = session.get('fp', '')
        current_fp = _session_fingerprint()
        if expected_fp and current_fp and not secrets.compare_digest(expected_fp, current_fp):
            session.clear()
            if request.path.startswith('/api/'):
                return jsonify({'ok': False, 'error': 'Session invalidated'}), 401
            return redirect(url_for('login_page'))


@app.errorhandler(413)
def _too_large(_err):
    return jsonify({'ok': False, 'error': f'File too large. Max {MAX_UPLOAD_MB}MB'}), 413


@app.after_request
def _security_headers(resp):
    frame_ancestors = "'none'"
    x_frame_opt = 'DENY'
    if request.path.startswith('/preview/'):
        x_frame_opt = 'SAMEORIGIN'
        frame_ancestors = "'self'"
    resp.headers['X-Frame-Options'] = x_frame_opt
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['Referrer-Policy'] = 'same-origin'
    resp.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    resp.headers['Cross-Origin-Opener-Policy'] = 'same-origin'
    resp.headers['Cross-Origin-Resource-Policy'] = 'same-origin'
    resp.headers['X-Permitted-Cross-Domain-Policies'] = 'none'
    resp.headers['Content-Security-Policy'] = (
        "default-src 'self'; "
        "script-src 'self' https://unpkg.com 'unsafe-inline'; "
        "style-src 'self' https://fonts.googleapis.com 'unsafe-inline'; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: blob:; "
        "connect-src 'self'; "
        "object-src 'self'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        f"frame-ancestors {frame_ancestors}"
    )
    if request.is_secure:
        resp.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    if (
        _is_path_or_subpath(request.path, ADMIN_PATH)
        or _is_path_or_subpath(request.path, LOGIN_PATH)
        or request.path.startswith('/api/')
    ):
        resp.headers['Cache-Control'] = 'no-store'
        resp.headers['Pragma'] = 'no-cache'
    # Avoid indexing sensitive auth/admin endpoints.
    if _is_path_or_subpath(request.path, ADMIN_PATH) or _is_path_or_subpath(request.path, LOGIN_PATH):
        resp.headers['X-Robots-Tag'] = 'noindex, nofollow, noarchive'
    return resp


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get('admin'):
            return f(*args, **kwargs)
        return redirect(url_for('login_page'))

    return decorated


@app.route('/')
def home():
    return app.send_static_file('index.html')


@app.route('/api/quote')
def quote():
    return jsonify({'quote': random.choice(QUOTES)})


def admin_index():
    return app.send_static_file('admin.html')


# explicitly block direct access to the static admin file URL
@app.route('/admin.html')
def admin_html_block():
    return ('Not found', 404)

def login_page():
    return app.send_static_file('login.html')


@app.route('/api/login', methods=['POST'])
def api_login():
    now_ts = _now()
    ip = _client_ip()
    locked, wait_seconds = _is_locked(ip, now_ts)
    if locked:
        return jsonify({'ok': False, 'error': f'Too many attempts. Try again in {wait_seconds}s'}), 429

    data = request.get_json(silent=True) or {}
    username = (data.get('username') or '').strip()
    password = (data.get('password') or '').strip()

    if not username or not password:
        return jsonify({'ok': False, 'error': 'Username and password are required'}), 400

    user_ok = username.lower() == ADMIN_USER.lower()
    pass_ok = _verify_admin_password(password)
    if user_ok and pass_ok:
        session.clear()
        session['admin'] = True
        session['csrf_token'] = secrets.token_urlsafe(32)
        session['upload_unlocked_until'] = 0
        session['fp'] = _session_fingerprint()
        _clear_failed_attempts(ip)
        _clear_unlock_failures(ip)
        return jsonify({'ok': True})

    _record_failed_attempt(ip, now_ts)
    return jsonify({'ok': False, 'error': 'Invalid username or password'}), 401


@app.route('/api/logout', methods=['POST'])
def api_logout():
    auth_error = _ensure_admin_session()
    if auth_error:
        return auth_error

    csrf_error = _ensure_csrf()
    if csrf_error:
        return csrf_error

    session.clear()
    return jsonify({'ok': True})


@app.route('/api/auth')
def api_auth():
    if session.get('admin'):
        return jsonify(
            {
                'authenticated': True,
                'csrf_token': session.get('csrf_token', ''),
                'upload_unlocked': _upload_unlocked(),
            }
        )
    return jsonify({'authenticated': False})


@app.route('/api/upload/unlock', methods=['POST'])
def unlock_upload():
    auth_error = _ensure_admin_session()
    if auth_error:
        return auth_error

    csrf_error = _ensure_csrf()
    if csrf_error:
        return csrf_error

    now_ts = _now()
    ip = _client_ip()
    locked, wait_seconds = _is_unlock_locked(ip, now_ts)
    if locked:
        return jsonify({'ok': False, 'error': f'Too many attempts. Try again in {wait_seconds}s'}), 429

    data = request.get_json(silent=True) or {}
    password = (data.get('password') or '').strip()
    if not password:
        return jsonify({'ok': False, 'error': 'Password is required'}), 400
    if not _verify_unlock_password(password):
        _record_unlock_failure(ip, now_ts)
        return jsonify({'ok': False, 'error': 'Invalid password'}), 401

    session['upload_unlocked_until'] = _now() + UPLOAD_UNLOCK_TTL_SECONDS
    _clear_unlock_failures(ip)
    return jsonify({'ok': True, 'upload_unlocked': True})


@app.route('/api/settings/credentials', methods=['GET', 'POST'])
def credentials_settings():
    global ADMIN_USER, ADMIN_PASS, ADMIN_PASS_HASH, UPLOAD_UNLOCK_PASS

    auth_error = _ensure_admin_session()
    if auth_error:
        return auth_error

    if request.method == 'GET':
        return jsonify(
            {
                'ok': True,
                'username': ADMIN_USER,
            }
        )

    csrf_error = _ensure_csrf()
    if csrf_error:
        return csrf_error

    data = request.get_json(silent=True) or {}
    username = (data.get('username') or '').strip()
    login_password = (data.get('login_password') or '').strip()
    unlock_password = (data.get('unlock_password') or '').strip()

    changed = False
    if username:
        if len(username) < 2 or len(username) > 40:
            return jsonify({'ok': False, 'error': 'Username must be 2-40 characters'}), 400
        ADMIN_USER = username
        _save_text_file(LOCAL_ADMIN_USER_FILE, ADMIN_USER)
        changed = True

    if login_password:
        if len(login_password) < 6:
            return jsonify({'ok': False, 'error': 'Login password must be at least 6 characters'}), 400
        ADMIN_PASS_HASH = ''
        ADMIN_PASS = login_password
        _save_text_file(LOCAL_ADMIN_PASS_FILE, ADMIN_PASS)
        changed = True

    if unlock_password:
        if len(unlock_password) < 4:
            return jsonify({'ok': False, 'error': 'Unlock password must be at least 4 characters'}), 400
        UPLOAD_UNLOCK_PASS = unlock_password
        _save_text_file(LOCAL_UPLOAD_UNLOCK_PASS_FILE, UPLOAD_UNLOCK_PASS)
        changed = True

    if not changed:
        return jsonify({'ok': False, 'error': 'No changes to save'}), 400

    return jsonify({'ok': True, 'username': ADMIN_USER})


@app.route('/api/upload', methods=['POST'])
def upload_file():
    auth_error = _ensure_admin_session()
    if auth_error:
        return auth_error

    csrf_error = _ensure_csrf()
    if csrf_error:
        return csrf_error

    if not _upload_unlocked():
        return jsonify({'ok': False, 'error': 'Upload locked. Enter password to unlock upload mode.'}), 403

    if 'file' not in request.files:
        return jsonify({'ok': False, 'error': 'No file part'}), 400

    f = request.files['file']
    if f.filename == '':
        return jsonify({'ok': False, 'error': 'No selected file'}), 400

    if not allowed_file(f.filename):
        return jsonify({'ok': False, 'error': 'File type not allowed (only PDF/DOCX)'}), 400

    category = request.form.get('category', '').strip() or 'general'
    safe_cat = secure_filename(category) or 'general'

    if _is_class_subject_category(safe_cat):
        current_count = _category_file_count(safe_cat)
        if current_count >= MAX_FILES_PER_SUBJECT:
            return jsonify(
                {
                    'ok': False,
                    'error': f'Max {MAX_FILES_PER_SUBJECT} files allowed for this subject',
                }
            ), 400

    target_dir = os.path.join(UPLOAD_FOLDER, safe_cat)
    os.makedirs(target_dir, exist_ok=True)

    filename = secure_filename(f.filename)
    save_path = os.path.join(target_dir, filename)
    f.save(save_path)

    return jsonify({'ok': True, 'filename': filename, 'category': safe_cat})


@app.route('/api/files')
def list_files():
    cls = request.args.get('class')
    files = []

    if cls:
        safe_cls = secure_filename(cls)
        folder = os.path.join(UPLOAD_FOLDER, safe_cls)
        if not os.path.isdir(folder):
            return jsonify({'files': []})
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                files.append({'name': name, 'url': f'/uploads/{safe_cls}/{name}', 'category': safe_cls})
        return jsonify({'files': files})

    for root, _, filenames in os.walk(UPLOAD_FOLDER):
        rel_root = os.path.relpath(root, UPLOAD_FOLDER)
        if rel_root.startswith('.trash') or rel_root == '.trash':
            continue
        for name in sorted(filenames):
            if rel_root == '.':
                url = f'/uploads/{name}'
                cat = 'general'
            else:
                url = f'/uploads/{rel_root}/{name}'
                cat = rel_root
            files.append({'name': name, 'url': url, 'category': cat})

    return jsonify({'files': files})


@app.route('/api/trash')
def list_trash():
    auth_error = _ensure_admin_session()
    if auth_error:
        return auth_error

    trash = []
    for root, _, filenames in os.walk(TRASH_FOLDER):
        rel_root = os.path.relpath(root, TRASH_FOLDER)
        for name in sorted(filenames):
            path = os.path.join(root, name)
            if os.path.isfile(path):
                parts = name.split('__', 1)
                try:
                    ts = int(parts[0])
                    orig = parts[1]
                except Exception:
                    ts = 0
                    orig = name
                cat = rel_root if rel_root != '.' else 'general'
                trash.append(
                    {
                        'stored_name': name,
                        'original_name': orig,
                        'deleted_at': ts,
                        'category': cat,
                        'path': f'/uploads/.trash/{cat}/{name}',
                    }
                )
    return jsonify({'trash': trash})


@app.route('/api/restore', methods=['POST'])
def restore_file():
    auth_error = _ensure_admin_session()
    if auth_error:
        return auth_error

    csrf_error = _ensure_csrf()
    if csrf_error:
        return csrf_error

    data = request.get_json(silent=True) or {}
    stored = secure_filename(data.get('stored_name', '') or '')
    category = secure_filename(data.get('category', 'general') or 'general')
    if not stored:
        return jsonify({'ok': False, 'error': 'Missing stored_name'}), 400

    src = os.path.join(TRASH_FOLDER, category, stored)
    if not os.path.isfile(src):
        return jsonify({'ok': False, 'error': 'Not found'}), 404

    orig = stored.split('__', 1)[1] if '__' in stored else stored
    if _is_class_subject_category(category):
        current_count = _category_file_count(category)
        if current_count >= MAX_FILES_PER_SUBJECT:
            return jsonify(
                {
                    'ok': False,
                    'error': f'Cannot restore: this subject already has {MAX_FILES_PER_SUBJECT} files',
                }
            ), 400
    dest_dir = os.path.join(UPLOAD_FOLDER, category) if category != 'general' else UPLOAD_FOLDER
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, orig)
    os.replace(src, dest)
    return jsonify({'ok': True, 'restored': orig})


@app.route('/api/trash/empty', methods=['POST'])
def empty_trash():
    auth_error = _ensure_admin_session()
    if auth_error:
        return auth_error

    csrf_error = _ensure_csrf()
    if csrf_error:
        return csrf_error

    data = request.get_json(silent=True) or request.form or {}
    stored = secure_filename(data.get('stored_name', '') or '')
    category = secure_filename(data.get('category', 'general') or 'general')
    if not stored:
        return jsonify({'ok': False, 'error': 'Missing stored_name'}), 400

    path = os.path.join(TRASH_FOLDER, category, stored)
    if not os.path.isfile(path):
        return jsonify({'ok': False, 'error': 'Not found'}), 404

    try:
        os.remove(path)
        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@app.route('/api/delete', methods=['POST'])
def delete_file():
    auth_error = _ensure_admin_session()
    if auth_error:
        return auth_error

    csrf_error = _ensure_csrf()
    if csrf_error:
        return csrf_error

    data = request.get_json(silent=True) or request.form or {}
    category = secure_filename(data.get('category', 'general') or 'general')
    filename = secure_filename(data.get('filename', '') or '')
    if not filename:
        return jsonify({'ok': False, 'error': 'Missing filename'}), 400

    if category == 'general':
        path = os.path.join(UPLOAD_FOLDER, filename)
    else:
        path = os.path.join(UPLOAD_FOLDER, category, filename)

    if not os.path.isfile(path):
        return jsonify({'ok': False, 'error': 'Not found'}), 404

    try:
        target_trash_dir = os.path.join(TRASH_FOLDER, category)
        os.makedirs(target_trash_dir, exist_ok=True)
        ts = int(time.time())
        trashed_name = f'{ts}__{filename}'
        os.replace(path, os.path.join(target_trash_dir, trashed_name))
        return jsonify({'ok': True, 'trashed': trashed_name})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    path = _safe_upload_abspath(filename)
    if not path or not os.path.isfile(path):
        return ('Not found', 404)
    return send_file(path, as_attachment=True, download_name=os.path.basename(path))


@app.route('/preview/<path:filename>')
def preview_file(filename):
    # Inline preview for PDFs/DOCX without forcing download
    path = _safe_upload_abspath(filename)
    if not path or not os.path.isfile(path):
        return ('Not found', 404)
    ext = os.path.splitext(path)[1].lower().lstrip('.')
    if ext not in ALLOWED_EXTENSIONS:
        return ('Not found', 404)
    mime, _ = mimetypes.guess_type(path)
    resp = send_file(path, mimetype=mime or 'application/octet-stream', as_attachment=False)
    # Ensure inline display
    resp.headers['Content-Disposition'] = f'inline; filename="{os.path.basename(path)}"'
    return resp


def cleanup_trash():
    cutoff = time.time() - (TRASH_RETENTION_DAYS * 86400)
    for root, _, files in os.walk(TRASH_FOLDER):
        for name in files:
            try:
                ts = int(name.split('__', 1)[0])
            except Exception:
                ts = 0
            if ts and ts < cutoff:
                try:
                    os.remove(os.path.join(root, name))
                except Exception:
                    pass


@app.route('/config.js')
def config_js():
    api_base = API_BASE or request.host_url.rstrip('/')
    content = (
        "window.APP_CONFIG = {"
        f"ADMIN_PATH: {ADMIN_PATH!r}, "
        f"LOGIN_PATH: {LOGIN_PATH!r}, "
        f"API_BASE: {api_base!r}"
        "};"
    )
    return Response(content, mimetype='application/javascript')


@app.route('/api/subjects', methods=['GET', 'POST', 'OPTIONS'])
def subjects_api():
    return _subjects_api_impl()


@app.route('/api/subjects/set', methods=['GET', 'POST', 'OPTIONS'])
def subjects_api_set():
    return _subjects_api_impl(force_write=True)


def _subjects_api_impl(force_write=False):
    if request.method == 'OPTIONS':
        return ('', 204)

    if request.method == 'GET' and not force_write:
        mode = (request.args.get('mode') or '').strip().lower()
        if mode != 'set':
            cls = secure_filename((request.args.get('class') or '').strip().lower())
            names = _load_subject_names()
            if cls:
                if cls not in CLASS_CATEGORIES:
                    return jsonify({'ok': False, 'error': 'Invalid class'}), 400
                return jsonify({'ok': True, 'class': cls, 'subjects': names.get(cls, {})})
            return jsonify({'ok': True, 'subjects': names})

    auth_error = _ensure_admin_session()
    if auth_error:
        return auth_error

    if request.method == 'GET':
        expected = session.get('csrf_token', '')
        provided = (request.args.get('csrf_token') or '').strip()
        if not expected or not provided or not secrets.compare_digest(expected, provided):
            return jsonify({'ok': False, 'error': 'Invalid CSRF token'}), 403
        cls = secure_filename((request.args.get('class') or '').strip().lower())
        subject = secure_filename((request.args.get('subject') or '').strip().lower())
        name = (request.args.get('name') or '').strip()
    else:
        csrf_error = _ensure_csrf()
        if csrf_error:
            return csrf_error
        data = request.get_json(silent=True) or request.form or {}
        cls = secure_filename((data.get('class') or '').strip().lower())
        subject = secure_filename((data.get('subject') or '').strip().lower())
        name = (data.get('name') or '').strip()

    if cls not in CLASS_CATEGORIES:
        return jsonify({'ok': False, 'error': 'Invalid class'}), 400
    if subject not in SUBJECT_SLOTS:
        return jsonify({'ok': False, 'error': 'Invalid subject'}), 400
    if not name:
        return jsonify({'ok': False, 'error': 'Name is required'}), 400

    clean = ' '.join(name.split())[:60]
    names = _load_subject_names()
    names.setdefault(cls, {})[subject] = clean
    if not _save_subject_names(names):
        return jsonify({'ok': False, 'error': 'Failed to save subject names'}), 500
    return jsonify({'ok': True, 'class': cls, 'subject': subject, 'name': clean})

# Register admin/login with configurable paths
app.add_url_rule(ADMIN_PATH, 'admin_index', login_required(admin_index))
app.add_url_rule(LOGIN_PATH, 'login_page', login_page)

# Hide default well-known paths if custom paths are used
@app.route('/admin')
def admin_alias_block():
    if ADMIN_PATH != '/admin':
        return ('Not found', 404)
    return redirect(ADMIN_PATH)

@app.route('/login')
def login_alias_block():
    if LOGIN_PATH != '/login':
        return ('Not found', 404)
    return redirect(LOGIN_PATH)


cleanup_trash()

if __name__ == '__main__':
    app.run(
        host=os.environ.get('HOST', '0.0.0.0').strip() or '0.0.0.0',
        port=int(os.environ.get('PORT', '5000').strip() or '5000'),
        debug=os.environ.get('FLASK_DEBUG', '0').strip() == '1',
    )

