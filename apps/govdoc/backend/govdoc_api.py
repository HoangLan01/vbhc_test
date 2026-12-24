"""Backend nghiệp vụ độc lập: văn bản đến, công việc, đơn vị và người xử lý."""
import base64
import hashlib
import inspect
import json
import logging
import secrets
import sqlite3
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from services import propose_tasks, read_document, suggest_departments
from ai_runtime import LocalAI, AIUnavailable
from holdout_guard import source_reserved,RESERVATION

ROOT = Path(__file__).resolve().parents[3]
CENTRAL = {'admin', 'clerk'}
DEPARTMENT_ROLES = {'department_clerk', 'manager', 'staff'}
COOKIE = 'sf_operations_session'


def now():
    return datetime.now(timezone.utc).isoformat()


def today():
    return datetime.now(timezone(timedelta(hours=7))).date().isoformat()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


def public_user(user):
    return {k: user[k] for k in ('id', 'username', 'display_name', 'role', 'department_id', 'active')}


class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class Credentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=64, pattern=r'^[a-zA-Z0-9_.-]+$')
    password: str = Field(min_length=12, max_length=128)


class UserInput(Credentials):
    display_name: str = Field(min_length=1, max_length=100)
    role: str
    department_id: str = ''


class DepartmentInput(Model):
    code: str = Field(min_length=1, max_length=32, pattern=r'^[A-Za-z0-9_-]+$')
    name: str = Field(min_length=1, max_length=200)
    functions: str = Field(default='', max_length=10000)
    authority: str = Field(default='', max_length=2000)
    valid_from: str = ''
    valid_to: str = ''


class DocumentInput(Model):
    title: str = Field(min_length=1, max_length=500)
    number: str = Field(default='', max_length=100)
    issuer: str = Field(default='', max_length=300)
    issued_date: str = ''
    urgency: str = 'normal'
    filename: str = Field(min_length=1, max_length=200)
    content_base64: str = Field(min_length=1, max_length=28_000_000)
    ocr: bool = False
    auto_analyze: bool = False
    # Giao diện chạy phân tích ở nền để không treo khi văn bản dài.
    background: bool = False


class TaskInput(Model):
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1, max_length=20000)
    source_actor: str = Field(default='', max_length=1000)
    deadline_raw: str = Field(default='', max_length=1000)
    due_date: str = ''
    deliverable: str = Field(default='', max_length=2000)
    source_quote: str = Field(default='', max_length=20000)
    source_location: str = Field(default='', max_length=300)


class TaskUpdate(TaskInput):
    version: int = Field(ge=1)


class Dispatch(Model):
    version: int = Field(ge=1)
    department_id: str
    note: str = Field(min_length=1, max_length=4000)
    suggestion_id: str = ''


class Assign(Model):
    version: int = Field(ge=1)
    user_id: int
    note: str = Field(min_length=1, max_length=4000)


class Transition(Model):
    version: int = Field(ge=1)
    action: str
    note: str = Field(min_length=1, max_length=4000)


class TaskRef(Model):
    task_id: str = Field(min_length=1, max_length=64)
    version: int = Field(ge=1)


class SuggestedDispatch(TaskRef):
    suggestion_id: str = Field(min_length=1, max_length=64)
    department_id: str = Field(min_length=1, max_length=64)


class BulkDispatch(Model):
    """Cán bộ xác nhận một lần các gợi ý đã xem; mỗi dòng phải khớp gợi ý mới nhất."""
    items: list[SuggestedDispatch] = Field(min_length=1, max_length=500)
    note: str = Field(min_length=1, max_length=4000)


class BulkCancel(Model):
    items: list[TaskRef] = Field(min_length=1, max_length=500)
    note: str = Field(min_length=1, max_length=4000)


class BulkRoute(Model):
    only_missing: bool = True


class AnalysisJobInput(Model):
    reanalyze: bool = False
    note: str = Field(default='', max_length=4000)


def check_date(value):
    if value:
        date.fromisoformat(value)


class Database:
    def __init__(self, data_dir):
        self.directory = Path(data_dir).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        (self.directory / 'documents').mkdir(exist_ok=True)
        self.path = self.directory / 'operations.sqlite3'
        self.lock = threading.RLock()
        self.failures = defaultdict(deque)
        with self.connect() as db:
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version not in {0, 1}:
                raise RuntimeError('Phiên bản cơ sở dữ liệu chưa được hỗ trợ; không tự ghi đè.')
            db.executescript('''
                CREATE TABLE IF NOT EXISTS departments(
                    id TEXT PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
                    functions TEXT NOT NULL, authority TEXT NOT NULL,
                    valid_from TEXT NOT NULL, valid_to TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
                CREATE TABLE IF NOT EXISTS users(
                    id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL, role TEXT NOT NULL,
                    department_id TEXT REFERENCES departments(id), active INTEGER NOT NULL DEFAULT 1);
                CREATE TABLE IF NOT EXISTS logins(
                    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
                    csrf TEXT NOT NULL, expires REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS documents(
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, number TEXT NOT NULL, issuer TEXT NOT NULL,
                    issued_date TEXT NOT NULL, urgency TEXT NOT NULL, filename TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL, source_path TEXT NOT NULL, blocks_json TEXT NOT NULL,
                    parse_error TEXT NOT NULL, created_at TEXT NOT NULL, created_by INTEGER NOT NULL REFERENCES users(id));
                CREATE TABLE IF NOT EXISTS tasks(
                    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
                    title TEXT NOT NULL, content TEXT NOT NULL, source_actor TEXT NOT NULL,
                    deadline_raw TEXT NOT NULL, due_date TEXT NOT NULL, deliverable TEXT NOT NULL,
                    source_quote TEXT NOT NULL, source_location TEXT NOT NULL, origin TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft', department_id TEXT REFERENCES departments(id),
                    assignee_id INTEGER REFERENCES users(id), version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS analyses(
                    id TEXT PRIMARY KEY, document_id TEXT UNIQUE NOT NULL REFERENCES documents(id),
                    method TEXT NOT NULL, output_json TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS reanalyses(
                    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
                    method TEXT NOT NULL, output_json TEXT NOT NULL, note TEXT NOT NULL,
                    created_at TEXT NOT NULL, created_by INTEGER NOT NULL REFERENCES users(id));
                CREATE TABLE IF NOT EXISTS task_ai_suggestions(
                    id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id),
                    task_version INTEGER NOT NULL, result_json TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events(
                    id INTEGER PRIMARY KEY, document_id TEXT NOT NULL, task_id TEXT NOT NULL,
                    actor_id INTEGER NOT NULL REFERENCES users(id), action TEXT NOT NULL,
                    note TEXT NOT NULL, detail_json TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TRIGGER IF NOT EXISTS event_no_delete BEFORE DELETE ON events
                    BEGIN SELECT RAISE(ABORT,'append only'); END;
                CREATE TRIGGER IF NOT EXISTS event_no_update BEFORE UPDATE ON events
                    BEGIN SELECT RAISE(ABORT,'append only'); END;
                PRAGMA user_version=1;
            ''')

    @contextmanager
    def connect(self, write=False):
        connection = sqlite3.connect(self.path, timeout=20)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys=ON')
        try:
            if write:
                connection.execute('BEGIN IMMEDIATE')
            with connection:
                yield connection
        finally:
            connection.close()

    def event(self, db, user, action, doc='', task='', note='', detail=None):
        db.execute('INSERT INTO events(document_id,task_id,actor_id,action,note,detail_json,created_at) VALUES(?,?,?,?,?,?,?)',
                   (doc, task, user['id'], action, note, json.dumps(detail or {}, ensure_ascii=False), now()))

    def visible(self, user, task):
        if user['role'] in CENTRAL:
            return True
        if task['status'] in {'draft', 'cancelled'}:
            return False
        if user['role'] in {'department_clerk', 'manager'}:
            return bool(user['department_id']) and task['department_id'] == user['department_id']
        return task['assignee_id'] == user['id']

    def tasks(self, db, user, doc=None):
        sql = '''SELECT t.*,d.name AS department_name,u.display_name AS assignee_name,
                 doc.title AS document_title,doc.number AS document_number FROM tasks t
                 JOIN documents doc ON doc.id=t.document_id
                 LEFT JOIN departments d ON d.id=t.department_id LEFT JOIN users u ON u.id=t.assignee_id'''
        rows = db.execute(sql + (' WHERE t.document_id=?' if doc else '') + ' ORDER BY t.created_at,t.rowid', (doc,) if doc else ()).fetchall()
        return [dict(r) for r in rows if self.visible(user, r)]

    def document(self, db, user, doc_id):
        doc = db.execute('SELECT * FROM documents WHERE id=?', (doc_id,)).fetchone()
        if not doc or (user['role'] not in CENTRAL and not self.tasks(db, user, doc_id)):
            raise HTTPException(404, 'Không tìm thấy văn bản được phép xem.')
        return dict(doc)

    def task(self, db, user, task_id, version=None):
        row = db.execute('SELECT * FROM tasks WHERE id=?', (task_id,)).fetchone()
        if not row or not self.visible(user, row):
            raise HTTPException(404, 'Không tìm thấy công việc được phép xử lý.')
        if version is not None and row['version'] != version:
            raise HTTPException(409, 'Công việc đã thay đổi. Tải lại trước khi lưu.')
        return dict(row)

    def department(self, db, identifier):
        dep = db.execute('SELECT * FROM departments WHERE id=? AND active=1', (identifier,)).fetchone()
        if not dep or (dep['valid_from'] and dep['valid_from'] > today()) or (dep['valid_to'] and dep['valid_to'] < today()):
            raise ValueError('Đơn vị không hoạt động hoặc nằm ngoài thời gian hiệu lực.')
        return dep

    def add_task(self, db, user, doc_id, payload, origin='manual'):
        check_date(payload.due_date)
        task_id = uuid.uuid4().hex
        data = payload.model_dump()
        if data['source_quote']:
            doc = self.document(db, user, doc_id)
            blocks = json.loads(doc['blocks_json'])
            if not any(data['source_quote'] in b['text'] and (not data['source_location'] or b['location'] == data['source_location']) for b in blocks):
                raise ValueError('Trích đoạn nguồn chưa khớp nội dung đã đọc tại vị trí này.')
        columns = ['id', 'document_id', *data, 'origin', 'created_at', 'updated_at']
        values = [task_id, doc_id, *data.values(), origin, now(), now()]
        db.execute(f'INSERT INTO tasks({",".join(columns)}) VALUES({",".join("?" for _ in values)})', values)
        self.event(db, user, 'task_created', doc_id, task_id, detail={'origin': origin})
        return task_id


def create_app(data_dir=None, frontend_dir=None, ai=None, pipeline='default'):
    if pipeline not in {'default', 'research'}:
        raise ValueError('Chế độ pipeline không hợp lệ.')
    store = Database(data_dir or ROOT / 'data/operational')
    frontend = Path(frontend_dir or ROOT / 'apps/govdoc/frontend/dist')
    app = FastAPI(title='SF2026 · Điều hành văn bản', docs_url='/api/docs', openapi_url='/api/openapi.json', redoc_url=None)
    app.state.store = store
    if ai is None and pipeline == 'research':
        # keep_models_loaded/preload_models trong config/ai_research_runtime.json chọn bản giữ mô hình trong RAM.
        from fast_runtime import create_research_ai
        ai = create_research_ai()
    app.state.ai = ai or LocalAI(config=None if store.directory == (ROOT/'data/operational').resolve() else {})
    app.state.holdout_reservation_path = RESERVATION

    @app.middleware('http')
    async def boundary(request, call_next):
        if request.url.hostname not in {'localhost', '127.0.0.1', 'testserver'}:
            return JSONResponse({'detail': 'Phiên bản này chỉ hỗ trợ chạy cục bộ.'}, 403)
        origin = request.headers.get('origin')
        if origin and origin != f'{request.url.scheme}://{request.url.netloc}':
            return JSONResponse({'detail': 'Nguồn yêu cầu không hợp lệ.'}, 403)
        if int(request.headers.get('content-length', '0')) > 28_100_000:
            return JSONResponse({'detail': 'Tài liệu quá lớn.'}, 413)
        response = await call_next(request)
        response.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                                 'Referrer-Policy': 'same-origin', 'X-Frame-Options': 'SAMEORIGIN'})
        return response

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({'detail': str(exc)}, 400)

    @app.exception_handler(AIUnavailable)
    async def ai_unavailable(request, exc):
        return JSONResponse({'detail': str(exc)}, 503)

    @app.exception_handler(sqlite3.IntegrityError)
    async def duplicate(request, exc):
        return JSONResponse({'detail': 'Mã/tên đăng nhập đã tồn tại hoặc liên kết dữ liệu không hợp lệ.'}, 409)

    def current(request: Request):
        with store.connect() as db:
            user = db.execute('SELECT u.*,l.csrf FROM logins l JOIN users u ON u.id=l.user_id '
                              'WHERE token_hash=? AND expires>? AND u.active=1',
                              (digest(request.cookies.get(COOKIE, '')), time.time())).fetchone()
        if not user:
            raise HTTPException(401, 'Vui lòng đăng nhập.')
        if request.method not in {'GET', 'HEAD'} and not secrets.compare_digest(request.headers.get('x-csrf-token', ''), user['csrf']):
            raise HTTPException(403, 'Phiên bảo vệ không hợp lệ. Tải lại trang.')
        return dict(user)

    def central(user=Depends(current)):
        if user['role'] not in CENTRAL:
            raise HTTPException(403, 'Chỉ văn thư/quản trị được thực hiện bước này.')
        return user

    def admin(user=Depends(current)):
        if user['role'] != 'admin':
            raise HTTPException(403, 'Cần quyền quản trị.')
        return user

    def issue(db, user):
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        db.execute('DELETE FROM logins WHERE expires<?', (time.time(),))
        db.execute('INSERT INTO logins VALUES(?,?,?,?)', (digest(token), user['id'], csrf, time.time() + 28800))
        response = JSONResponse(dict(user=public_user(user), csrf=csrf))
        response.set_cookie(COOKIE, token, httponly=True, samesite='strict', max_age=28800)
        return response

    @app.get('/api/health')
    def health():
        return {'status': 'ok', 'service': 'document_operations', 'schema_version': 1}

    @app.get('/api/setup')
    def setup():
        with store.connect() as db:
            return {'needs_setup': not db.execute('SELECT 1 FROM users LIMIT 1').fetchone()}

    @app.post('/api/setup')
    def bootstrap(payload: Credentials):
        with store.connect(write=True) as db:
            if db.execute('SELECT 1 FROM users LIMIT 1').fetchone():
                raise HTTPException(409, 'Hệ thống đã được khởi tạo.')
            db.execute('INSERT INTO users(username,display_name,password_hash,role) VALUES(?,?,?,?)',
                       (payload.username.lower(), 'Quản trị hệ thống', password_hash(payload.password), 'admin'))
            user = db.execute('SELECT * FROM users').fetchone()
            store.event(db, user, 'system_initialized')
            return issue(db, user)

    @app.post('/api/login')
    def login(payload: Credentials, request: Request):
        key = request.client.host if request.client else 'local'
        with store.lock:
            attempts = store.failures[key]
            while attempts and attempts[0] < time.time() - 300:
                attempts.popleft()
            if len(attempts) >= 10:
                raise HTTPException(429, 'Quá nhiều lần đăng nhập sai. Thử lại sau 5 phút.')
            with store.connect(write=True) as db:
                user = db.execute('SELECT * FROM users WHERE username=? AND active=1', (payload.username.lower(),)).fetchone()
                saved = user['password_hash'] if user else password_hash('dummy-password-123', '00' * 16)
                if not user or not secrets.compare_digest(password_hash(payload.password, saved.split(':')[0]), saved):
                    attempts.append(time.time())
                    raise HTTPException(401, 'Tên đăng nhập hoặc mật khẩu không đúng.')
                attempts.clear()
                store.event(db, user, 'login')
                return issue(db, user)

    @app.get('/api/me')
    def me(user=Depends(current)):
        return dict(user=public_user(user), csrf=user['csrf'])

    @app.get('/api/ai/status')
    def ai_status(user=Depends(current)):
        return app.state.ai.status()

    @app.post('/api/logout')
    def logout(request: Request, user=Depends(current)):
        with store.connect(write=True) as db:
            db.execute('DELETE FROM logins WHERE token_hash=?', (digest(request.cookies.get(COOKIE, '')),))
            store.event(db, user, 'logout')
        response = JSONResponse({'ok': True})
        response.delete_cookie(COOKIE)
        return response

    @app.get('/api/departments')
    def departments(user=Depends(current)):
        with store.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM departments ORDER BY name')]

    @app.post('/api/departments')
    def new_department(payload: DepartmentInput, user=Depends(admin)):
        check_date(payload.valid_from)
        check_date(payload.valid_to)
        if payload.valid_from and payload.valid_to and payload.valid_from > payload.valid_to:
            raise ValueError('Thời gian hiệu lực không hợp lệ.')
        with store.connect(write=True) as db:
            identifier = uuid.uuid4().hex
            db.execute('INSERT INTO departments(id,code,name,functions,authority,valid_from,valid_to) VALUES(?,?,?,?,?,?,?)',
                       (identifier, payload.code, payload.name, payload.functions, payload.authority, payload.valid_from, payload.valid_to))
            store.event(db, user, 'department_created', detail={'department_id': identifier, 'code': payload.code})
            return {'id': identifier}

    @app.get('/api/users')
    def users(user=Depends(current)):
        with store.connect() as db:
            rows = db.execute('SELECT * FROM users ORDER BY display_name').fetchall()
        return [public_user(r) for r in rows if user['role'] in CENTRAL or
                (user['role'] == 'manager' and r['department_id'] == user['department_id']) or r['id'] == user['id']]

    @app.post('/api/users')
    def new_user(payload: UserInput, user=Depends(admin)):
        if payload.role not in CENTRAL | DEPARTMENT_ROLES:
            raise ValueError('Vai trò không hợp lệ.')
        with store.connect(write=True) as db:
            if payload.department_id:
                store.department(db, payload.department_id)
            if payload.role in DEPARTMENT_ROLES and not payload.department_id:
                raise ValueError('Cần chọn đơn vị công tác cho tài khoản thuộc phòng.')
            db.execute('INSERT INTO users(username,display_name,password_hash,role,department_id) VALUES(?,?,?,?,?)',
                       (payload.username.lower(), payload.display_name, password_hash(payload.password), payload.role, payload.department_id or None))
            store.event(db, user, 'user_created', detail={'username': payload.username, 'role': payload.role})
        return {'ok': True}

    @app.get('/api/documents')
    def documents(user=Depends(current)):
        with store.connect() as db:
            tasks = store.tasks(db, user)
            allowed = {t['document_id'] for t in tasks}
            result = []
            for row in db.execute('SELECT * FROM documents ORDER BY created_at DESC'):
                if user['role'] not in CENTRAL and row['id'] not in allowed:
                    continue
                relevant = [t for t in tasks if t['document_id'] == row['id'] and t['status'] != 'cancelled']
                job = job_view(row['id']) if user['role'] in CENTRAL else None
                result.append({k: row[k] for k in ('id', 'title', 'number', 'issuer', 'issued_date', 'urgency', 'filename', 'parse_error', 'created_at')} |
                              dict(task_count=len(relevant), completed=sum(t['status'] == 'completed' for t in relevant),
                                   pending=sum(t['status'] == 'draft' for t in relevant),
                                   analysis_status=job['status'] if job else ''))
            return result

    @app.post('/api/documents')
    def intake(payload: DocumentInput, user=Depends(central)):
        check_date(payload.issued_date)
        if payload.urgency not in {'normal', 'urgent', 'very_urgent'}:
            raise ValueError('Độ khẩn không hợp lệ.')
        suffix = Path(payload.filename).suffix.lower()
        if suffix not in {'.pdf', '.docx', '.txt'}:
            raise ValueError('Chỉ nhận PDF, DOCX hoặc TXT UTF-8.')
        content = base64.b64decode(payload.content_base64, validate=True)
        if not content or len(content) > 20_000_000:
            raise ValueError('Tài liệu phải có nội dung và không quá 20 MB.')
        identifier = uuid.uuid4().hex
        path = store.directory / 'documents' / (identifier + suffix)
        path.write_bytes(content)
        error = ''
        try:
            reader = getattr(app.state.ai, 'read_document', read_document)
            blocks = reader(path, payload.ocr)
            if not blocks:
                error = 'Chưa đọc được nội dung; mở bản gốc hoặc tiếp nhận lại với OCR để dùng gợi ý máy.'
        except Exception:
            blocks = []
            error = 'Đọc nội dung tự động chưa thành công; bản gốc được giữ để xem và giao việc thủ công.'
        with store.connect(write=True) as db:
            db.execute('INSERT INTO documents VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (identifier, payload.title, payload.number, payload.issuer, payload.issued_date,
                        payload.urgency, Path(payload.filename).name, hashlib.sha256(content).hexdigest(),
                        path.name, json.dumps(blocks, ensure_ascii=False), error, now(), user['id']))
            store.event(db, user, 'document_received', identifier, detail={'source_sha256': hashlib.sha256(content).hexdigest()})
        response = {'id': identifier, 'parse_error': error}
        if payload.auto_analyze and not error:
            try:
                if payload.background:
                    with store.connect() as db:
                        analysis_precheck(db, user, identifier, False)
                    response['analysis_job'] = start_job(identifier, user)
                else:
                    response['analysis'] = analyze_document(identifier, user)
            except HTTPException as exc:
                response['analysis_error'] = exc.detail
            except (AIUnavailable, ValueError) as exc:
                response['analysis_error'] = str(exc)
        return response

    # ---- Phân tích nền: một job mỗi văn bản, chạy tuần tự vì model dùng chung RAM/CPU ----
    jobs, jobs_lock, job_slot = {}, threading.Lock(), threading.Lock()
    app.state.analysis_jobs = jobs
    log = logging.getLogger('govdoc.analysis')

    def job_view(doc_id):
        with jobs_lock:
            job = jobs.get(doc_id)
            return dict(job) if job else None

    def update_job(doc_id, **values):
        with jobs_lock:
            if doc_id in jobs:
                jobs[doc_id].update(values, updated_at=now())

    def active_jobs():
        with jobs_lock:
            return [j['document_id'] for j in jobs.values() if j['status'] in {'queued', 'running'}]

    def start_job(doc_id, user, reanalyze=False, note=''):
        with jobs_lock:
            current = jobs.get(doc_id)
            if current and current['status'] in {'queued', 'running'}:
                raise HTTPException(409, 'Văn bản đang được phân tích; vui lòng chờ kết quả.')
            queued = sum(j['status'] in {'queued', 'running'} for j in jobs.values())
            jobs[doc_id] = dict(id=uuid.uuid4().hex, document_id=doc_id, status='queued', phase='queued',
                done=0, total=0, queue_ahead=queued, reanalyze=reanalyze, started_at=now(), updated_at=now(),
                finished_at='', result=None, error='')

        def progress(phase, done, total):
            update_job(doc_id, phase=phase, done=done, total=total)

        def work():
            with job_slot:
                update_job(doc_id, status='running', phase='starting', queue_ahead=0)
                try:
                    result = analyze_document(doc_id, user, progress, reanalyze, note)
                    update_job(doc_id, status='completed', phase='done', result=result, finished_at=now())
                except HTTPException as exc:
                    update_job(doc_id, status='failed', error=str(exc.detail), finished_at=now())
                except (AIUnavailable, ValueError) as exc:
                    update_job(doc_id, status='failed', error=str(exc), finished_at=now())
                except Exception:
                    log.exception('Phân tích nền thất bại: %s', doc_id)
                    update_job(doc_id, status='failed', finished_at=now(),
                        error='Phân tích gặp lỗi ngoài dự kiến; có thể thử lại hoặc giao việc thủ công.')

        threading.Thread(target=work, name='analysis-' + doc_id[:8], daemon=True).start()
        return job_view(doc_id)

    @app.post('/api/documents/{doc_id}/analysis-job')
    def new_analysis_job(doc_id: str, payload: AnalysisJobInput, user=Depends(central)):
        if payload.reanalyze and not payload.note:
            raise ValueError('Ghi lý do phân tích lại để lưu vào lịch sử.')
        with store.connect() as db:
            analysis_precheck(db, user, doc_id, payload.reanalyze)
        return start_job(doc_id, user, payload.reanalyze, payload.note)

    @app.get('/api/documents/{doc_id}/analysis-job')
    def analysis_job(doc_id: str, user=Depends(central)):
        with store.connect() as db:
            store.document(db, user, doc_id)
        return job_view(doc_id) or dict(document_id=doc_id, status='none')

    @app.get('/api/documents/{doc_id}')
    def document(doc_id: str, user=Depends(current)):
        with store.connect() as db:
            doc = store.document(db, user, doc_id)
            doc['blocks'] = json.loads(doc.pop('blocks_json'))
            doc.pop('source_path')
            doc['tasks'] = store.tasks(db, user, doc_id)
            doc['analysis'] = dict(row) if (row := db.execute('SELECT id,method,created_at FROM analyses WHERE document_id=?', (doc_id,)).fetchone()) else None
            if doc['analysis']:
                latest = db.execute('SELECT method,created_at FROM reanalyses WHERE document_id=? ORDER BY rowid DESC LIMIT 1', (doc_id,)).fetchone()
                doc['analysis']['runs'] = 1 + db.execute('SELECT COUNT(*) FROM reanalyses WHERE document_id=?', (doc_id,)).fetchone()[0]
                if latest:
                    doc['analysis'].update(method=latest['method'], latest_at=latest['created_at'])
            if user['role'] in CENTRAL:
                doc['analysis_job'] = job_view(doc_id)
                suggestions = db.execute('''SELECT s.id, s.task_id, s.result_json FROM task_ai_suggestions s
                    JOIN tasks t ON t.id=s.task_id AND t.version=s.task_version
                    WHERE t.document_id=? AND t.status='draft' ORDER BY s.rowid DESC''', (doc_id,))
                latest = {}
                for row in suggestions:
                    if row['task_id'] not in latest:
                        latest[row['task_id']] = dict(json.loads(row['result_json']), suggestion_id=row['id'])
                for task in doc['tasks']:
                    task['routing_suggestion'] = latest.get(task['id'])
            return doc

    @app.get('/api/documents/{doc_id}/source')
    def source(doc_id: str, user=Depends(current)):
        with store.connect() as db:
            doc = store.document(db, user, doc_id)
        path = (store.directory / 'documents' / doc['source_path']).resolve()
        if not path.is_relative_to((store.directory / 'documents').resolve()) or not path.is_file():
            raise HTTPException(404, 'Không tìm thấy file nguồn.')
        if hashlib.sha256(path.read_bytes()).hexdigest() != doc['source_sha256']:
            raise HTTPException(409, 'File nguồn đã thay đổi so với lúc tiếp nhận.')
        return FileResponse(path, filename=doc['filename'], content_disposition_type='inline')

    @app.post('/api/documents/{doc_id}/analyze')
    def analyze(doc_id: str, user=Depends(central)):
        return analyze_document(doc_id, user)

    def analysis_precheck(db, user, doc_id, reanalyze=False):
        """Điều kiện chung cho phân tích đồng bộ, nền và phân tích lại."""
        doc = store.document(db, user, doc_id)
        if source_reserved(doc['source_sha256'],app.state.holdout_reservation_path):
            raise HTTPException(409,'Tài liệu đang được giữ riêng cho holdout nghiên cứu; chỉ xử lý thủ công, chưa chạy AI.')
        analyzed = db.execute('SELECT 1 FROM analyses WHERE document_id=?', (doc_id,)).fetchone()
        if analyzed and not reanalyze:
            raise HTTPException(409, 'Đã có kết quả đề xuất; không tạo trùng công việc.')
        if reanalyze and not analyzed:
            raise ValueError('Văn bản chưa được phân tích lần nào; dùng chức năng đề xuất công việc.')
        blocks = json.loads(doc['blocks_json'])
        if not blocks:
            raise ValueError('Chưa có nội dung đã đọc. Bạn vẫn có thể tạo công việc thủ công từ bản gốc.')
        return doc, blocks

    def accepts_progress(function):
        try:
            return 'progress' in inspect.signature(function).parameters
        except (TypeError, ValueError):
            return False

    def analyze_document(doc_id, user, progress=None, reanalyze=False, note=''):
        route_many = getattr(app.state.ai, 'route_many', None)
        with store.connect() as db:
            doc, blocks = analysis_precheck(db, user, doc_id, reanalyze)
            departments = [dict(r) for r in db.execute('SELECT * FROM departments ORDER BY id')] if route_many else []
        # Suy luận lâu không giữ transaction ghi SQLite, không chặn cập nhật công việc.
        analyzer = getattr(app.state.ai, 'analyze_document', None)
        if analyzer:
            result = analyzer(blocks, doc_id, progress=progress) if progress and accepts_progress(analyzer) else analyzer(blocks, doc_id)
        else:
            result = app.state.ai.analyze(blocks)
        result.setdefault('metadata', {})['document_source_sha256'] = doc['source_sha256']
        routing, routing_error = [], ''
        if route_many and result['tasks']:
            if progress:
                progress('routing', 0, len(result['tasks']))
            try:
                routing = route_many(result['tasks'], departments, today())
                if len(routing) != len(result['tasks']):
                    raise RuntimeError('Số gợi ý phòng không khớp với số nhiệm vụ.')
            except AIUnavailable as exc:
                routing_error = str(exc)
            result['metadata']['routing_error'] = routing_error
        if progress:
            progress('saving', 0, 0)
        with store.connect(write=True) as db:
            analyzed = db.execute('SELECT 1 FROM analyses WHERE document_id=?', (doc_id,)).fetchone()
            if analyzed and not reanalyze:
                raise HTTPException(409, 'Đã có kết quả đề xuất; không tạo trùng công việc.')
            if reanalyze and not analyzed:
                raise ValueError('Văn bản chưa được phân tích lần nào; dùng chức năng đề xuất công việc.')
            candidates = result['tasks']
            method = result['method']
            run_id = uuid.uuid4().hex
            replaced, skipped = [], []
            if reanalyze:
                # Chỉ thay việc nháp máy tạo mà chưa ai sửa/giao (version 1). Việc đã sửa,
                # đã giao, tạo thủ công hoặc do người hủy được giữ; không tạo lại việc trùng nguồn với chúng.
                superseded = {r['task_id'] for r in db.execute(
                    "SELECT task_id, detail_json FROM events WHERE document_id=? AND action='task_cancel'", (doc_id,))
                    if 'reanalysis_id' in json.loads(r['detail_json'])}
                kept = set()
                for t in store.tasks(db, user, doc_id):
                    if t['status'] == 'draft' and t['origin'] == 'machine_proposal' and t['version'] == 1:
                        db.execute("UPDATE tasks SET status='cancelled',department_id=NULL,assignee_id=NULL,version=version+1,updated_at=? WHERE id=?",
                                   (now(), t['id']))
                        store.event(db, user, 'task_cancel', doc_id, t['id'], 'Thay bằng kết quả phân tích lại. ' + note,
                                    {'previous_status': 'draft', 'reanalysis_id': run_id})
                        replaced.append(t['id'])
                    elif t['source_quote'] and t['id'] not in superseded:
                        kept.add((t['source_location'], t['source_quote']))
                skipped = [i for i, c in enumerate(candidates) if (c.get('source_location', ''), c.get('source_quote', '')) in kept]
            bindings = []
            for index, candidate in enumerate(candidates):
                if index in skipped:
                    continue
                task_id = store.add_task(db, user, doc_id, TaskInput(**candidate), 'machine_proposal')
                bindings.append(dict(task_id=task_id, prediction_index=index))
            result['task_bindings'] = bindings
            if reanalyze:
                result['metadata'].update(replaced_task_ids=replaced, skipped_existing_indexes=skipped)
            stored = json.dumps(candidates if method=='local_rules_v1' else result, ensure_ascii=False)
            if reanalyze:
                db.execute('INSERT INTO reanalyses VALUES(?,?,?,?,?,?,?)', (run_id, doc_id, method, stored, note, now(), user['id']))
            else:
                db.execute('INSERT INTO analyses VALUES(?,?,?,?,?)', (run_id, doc_id, method, stored, now()))
            for binding in bindings:
                if binding['prediction_index'] < len(routing):
                    record_suggestion(db, user, store.task(db, user, binding['task_id']), routing[binding['prediction_index']], departments)
            store.event(db, user, 'reanalysis_requested' if reanalyze else 'analysis_requested', doc_id, note,
                        detail={'method': method, 'candidates': len(candidates), 'run_id': run_id,
                                'replaced': len(replaced), 'skipped_existing': len(skipped)})
            routed = [routing[b['prediction_index']] for b in bindings if b['prediction_index'] < len(routing)]
            return {'created_tasks': len(bindings), 'method': method,
                    'routed_suggestions': sum(not r['abstain'] for r in routed), 'routing_error': routing_error,
                    'replaced_tasks': len(replaced), 'skipped_existing': len(skipped)}

    @app.get('/api/tasks/{task_id}/machine-proposal')
    def machine_proposal(task_id: str, user=Depends(current)):
        with store.connect() as db:
            task = store.task(db, user, task_id)
            row = db.execute('SELECT * FROM analyses WHERE document_id=?', (task['document_id'],)).fetchone()
            if not row or task['origin'] != 'machine_proposal':
                return None
            # Lần đầu nằm ở analyses; các lần phân tích lại lưu riêng, không ghi đè bản gốc.
            runs = [row, *db.execute('SELECT * FROM reanalyses WHERE document_id=? ORDER BY rowid DESC', (task['document_id'],))]
            for run in runs:
                original = json.loads(run['output_json'])
                if not isinstance(original, dict):
                    continue
                binding = next((b for b in original.get('task_bindings', []) if b['task_id'] == task_id), None)
                if binding is None:
                    continue
                index = binding['prediction_index']
                metadata = original.get('metadata', {})
                predictions = metadata.get('predictions', [])
                return dict(method=run['method'], created_at=run['created_at'],
                    task=original['tasks'][index], prediction=predictions[index] if predictions else None,
                    extractor=metadata.get('extractor'), phases=metadata.get('phases', []),
                    document_source_sha256=metadata.get('document_source_sha256'),
                    scope='MACHINE_PROPOSAL_NOT_GOLD')
            return None

    @app.post('/api/documents/{doc_id}/tasks')
    def create_task(doc_id: str, payload: TaskInput, user=Depends(central)):
        with store.connect(write=True) as db:
            store.document(db, user, doc_id)
            return {'id': store.add_task(db, user, doc_id, payload)}

    @app.get('/api/tasks')
    def tasks(user=Depends(current)):
        with store.connect() as db:
            return store.tasks(db, user)

    @app.put('/api/tasks/{task_id}')
    def update_task(task_id: str, payload: TaskUpdate, user=Depends(central)):
        check_date(payload.due_date)
        with store.connect(write=True) as db:
            task = store.task(db, user, task_id, payload.version)
            if task['status'] != 'draft':
                raise ValueError('Thu hồi công việc trước khi sửa nội dung đã giao.')
            data = payload.model_dump(exclude={'version'})
            if data['source_quote']:
                doc = store.document(db, user, task['document_id'])
                if not any(data['source_quote'] in b['text'] and (not data['source_location'] or b['location'] == data['source_location']) for b in json.loads(doc['blocks_json'])):
                    raise ValueError('Trích đoạn nguồn không khớp nội dung tại vị trí này.')
            db.execute(f'UPDATE tasks SET {",".join(k+"=?" for k in data)},version=version+1,updated_at=? WHERE id=?',
                       (*data.values(), now(), task_id))
            store.event(db, user, 'task_updated', task['document_id'], task_id, detail={'before': {k: task[k] for k in data}, 'after': data})
        return {'ok': True}

    @app.post('/api/tasks/{task_id}/dispatch')
    def dispatch(task_id: str, payload: Dispatch, user=Depends(central)):
        with store.connect(write=True) as db:
            task = store.task(db, user, task_id, payload.version)
            if task['status'] != 'draft':
                raise ValueError('Chỉ chuyển đơn vị khi công việc đang chờ giao.')
            store.department(db, payload.department_id)
            if payload.suggestion_id:
                suggestion = db.execute('SELECT * FROM task_ai_suggestions WHERE id=? AND task_id=?',
                                        (payload.suggestion_id, task_id)).fetchone()
                if not suggestion or suggestion['task_version'] != task['version']:
                    raise HTTPException(409, 'Gợi ý đã cũ hoặc không thuộc công việc này.')
            dispatch_task(db, user, task, payload.department_id, payload.suggestion_id, payload.note)
        return {'ok': True}

    def dispatch_task(db, user, task, department_id, suggestion_id, note, decision_type='human_assignment', batch_id=''):
        receiver = db.execute("SELECT 1 FROM users WHERE department_id=? AND role='department_clerk' AND active=1 LIMIT 1",
                              (department_id,)).fetchone()
        status = 'awaiting_receipt' if receiver else 'dispatched'
        db.execute('UPDATE tasks SET department_id=?,status=?,assignee_id=NULL,version=version+1,updated_at=? WHERE id=?',
                   (department_id, status, now(), task['id']))
        detail = {'department_id': department_id, 'decision_type': decision_type,
                  'suggestion_id': suggestion_id, 'requires_department_receipt': bool(receiver)}
        if batch_id:
            detail['batch_id'] = batch_id
        store.event(db, user, 'task_dispatched', task['document_id'], task['id'], note, detail)

    def document_task(db, user, doc_id, ref):
        task = store.task(db, user, ref.task_id, ref.version)
        if task['document_id'] != doc_id:
            raise HTTPException(404, 'Công việc không thuộc văn bản này.')
        return task

    @app.post('/api/documents/{doc_id}/dispatch-suggested')
    def dispatch_suggested(doc_id: str, payload: BulkDispatch, user=Depends(central)):
        """Xác nhận một lần các gợi ý cán bộ đã xem; lỗi ở bất kỳ dòng nào thì không chuyển dòng nào."""
        if len({i.task_id for i in payload.items}) != len(payload.items):
            raise ValueError('Danh sách xác nhận có công việc trùng.')
        batch = uuid.uuid4().hex
        with store.connect(write=True) as db:
            store.document(db, user, doc_id)
            for item in payload.items:
                task = document_task(db, user, doc_id, item)
                if task['status'] != 'draft':
                    raise ValueError(f'Công việc "{task["title"][:80]}" không còn ở trạng thái chờ giao.')
                latest = db.execute('SELECT * FROM task_ai_suggestions WHERE task_id=? AND task_version=? ORDER BY rowid DESC LIMIT 1',
                                    (task['id'], task['version'])).fetchone()
                if not latest or latest['id'] != item.suggestion_id:
                    raise HTTPException(409, f'Gợi ý của công việc "{task["title"][:80]}" đã thay đổi. Tải lại để xem gợi ý mới nhất.')
                suggestion = json.loads(latest['result_json'])
                if suggestion.get('abstain') or suggestion.get('proposed_department_id') != item.department_id:
                    raise ValueError('Chỉ xác nhận hàng loạt các công việc có đúng một phòng được gợi ý.')
                store.department(db, item.department_id)
                dispatch_task(db, user, task, item.department_id, item.suggestion_id, payload.note,
                              'human_bulk_confirmation_of_suggestion', batch)
            store.event(db, user, 'bulk_dispatch_confirmed', doc_id, note=payload.note,
                        detail={'batch_id': batch, 'tasks': [i.task_id for i in payload.items]})
        return {'dispatched': len(payload.items), 'batch_id': batch}

    @app.post('/api/documents/{doc_id}/tasks/cancel')
    def cancel_drafts(doc_id: str, payload: BulkCancel, user=Depends(central)):
        """Hủy nhiều việc nháp thừa; giữ bản ghi và lịch sử, không xóa dữ liệu."""
        if len({i.task_id for i in payload.items}) != len(payload.items):
            raise ValueError('Danh sách hủy có công việc trùng.')
        batch = uuid.uuid4().hex
        with store.connect(write=True) as db:
            store.document(db, user, doc_id)
            for item in payload.items:
                task = document_task(db, user, doc_id, item)
                if task['status'] != 'draft':
                    raise ValueError('Hủy hàng loạt chỉ áp dụng cho công việc chưa giao đơn vị.')
                db.execute("UPDATE tasks SET status='cancelled',department_id=NULL,assignee_id=NULL,version=version+1,updated_at=? WHERE id=?",
                           (now(), task['id']))
                store.event(db, user, 'task_cancel', doc_id, task['id'], payload.note,
                            {'previous_status': 'draft', 'batch_id': batch})
        return {'cancelled': len(payload.items), 'batch_id': batch}

    @app.post('/api/documents/{doc_id}/routing-suggestions')
    def route_document(doc_id: str, payload: BulkRoute, user=Depends(central)):
        """Tính gợi ý phòng cho các việc nháp (mặc định: việc chưa có gợi ý hiện hành)."""
        if active_jobs():
            raise HTTPException(409, 'Hệ thống đang phân tích văn bản; thử lại khi phân tích xong.')
        with store.connect() as db:
            store.document(db, user, doc_id)
            drafts = [t for t in store.tasks(db, user, doc_id) if t['status'] == 'draft']
            if payload.only_missing:
                current = {r[0] for r in db.execute('''SELECT s.task_id FROM task_ai_suggestions s
                    JOIN tasks t ON t.id=s.task_id AND t.version=s.task_version WHERE t.document_id=?''', (doc_id,))}
                drafts = [t for t in drafts if t['id'] not in current]
            deps = [dict(r) for r in db.execute('SELECT * FROM departments ORDER BY id')]
        if not drafts:
            return dict(suggested=0, routed=0, abstained=0, skipped=0)
        route_many = getattr(app.state.ai, 'route_many', None)
        results = route_many(drafts, deps, today()) if route_many else [app.state.ai.route(t, deps, today()) for t in drafts]
        if len(results) != len(drafts):
            raise RuntimeError('Số gợi ý phòng không khớp với số nhiệm vụ.')
        saved = []
        with store.connect(write=True) as db:
            for task, result in zip(drafts, results):
                row = db.execute('SELECT * FROM tasks WHERE id=?', (task['id'],)).fetchone()
                # Việc đã sửa/giao trong lúc tính thì bỏ qua, không gắn gợi ý cũ.
                if row and row['status'] == 'draft' and row['version'] == task['version']:
                    record_suggestion(db, user, dict(row), result, deps)
                    saved.append(result)
        return dict(suggested=len(saved), routed=sum(not r['abstain'] for r in saved),
                    abstained=sum(bool(r['abstain']) for r in saved), skipped=len(drafts) - len(saved))

    @app.get('/api/tasks/{task_id}/routing-suggestions')
    def routing_suggestions(task_id: str, user=Depends(central)):
        with store.connect() as db:
            task = store.task(db, user, task_id)
            deps = [dict(r) for r in db.execute('SELECT * FROM departments')]
            return app.state.ai.route(task, deps, today())

    @app.post('/api/tasks/{task_id}/routing-suggestions')
    def save_routing_suggestions(task_id: str, user=Depends(central)):
        with store.connect() as db:
            task = store.task(db, user, task_id)
            deps = [dict(r) for r in db.execute('SELECT * FROM departments ORDER BY id')]
        result = app.state.ai.route(task, deps, today())
        with store.connect(write=True) as db:
            store.task(db, user, task_id, task['version'])
            return record_suggestion(db, user, task, result, deps)

    def record_suggestion(db, user, task, result, departments):
        snapshot = dict(result, department_config_sha256=digest(json.dumps(departments, sort_keys=True, ensure_ascii=False)))
        identifier = uuid.uuid4().hex
        db.execute('INSERT INTO task_ai_suggestions VALUES(?,?,?,?,?)',
                   (identifier, task['id'], task['version'], json.dumps(snapshot, ensure_ascii=False), now()))
        store.event(db, user, 'routing_suggested', task['document_id'], task['id'],
                    detail={'suggestion_id': identifier, 'method': result['method'], 'abstain': result['abstain']})
        return dict(snapshot, suggestion_id=identifier)

    @app.post('/api/tasks/{task_id}/assign')
    def assign(task_id: str, payload: Assign, user=Depends(current)):
        if user['role'] not in CENTRAL | {'manager'}:
            raise HTTPException(403, 'Không có quyền phân công.')
        with store.connect(write=True) as db:
            task = store.task(db, user, task_id, payload.version)
            if task['status'] == 'awaiting_receipt':
                raise HTTPException(409, 'Văn thư phòng cần xác nhận nhận nhiệm vụ trước khi phân công.')
            if task['status'] != 'dispatched':
                raise ValueError('Chỉ phân công công việc đang chờ phòng bố trí xử lý.')
            store.department(db, task['department_id'])
            person = db.execute('SELECT * FROM users WHERE id=? AND active=1', (payload.user_id,)).fetchone()
            if not person or person['role'] != 'staff' or person['department_id'] != task['department_id']:
                raise ValueError('Cần chọn chuyên viên đang hoạt động thuộc đúng phòng.')
            db.execute("UPDATE tasks SET assignee_id=?,status='assigned',version=version+1,updated_at=? WHERE id=?",
                       (payload.user_id, now(), task_id))
            store.event(db, user, 'task_assigned', task['document_id'], task_id, payload.note, {'user_id': payload.user_id})
        return {'ok': True}

    @app.post('/api/tasks/{task_id}/transition')
    def transition(task_id: str, payload: Transition, user=Depends(current)):
        with store.connect(write=True) as db:
            task = store.task(db, user, task_id, payload.version)
            action = payload.action
            if action == 'receive' and user['role'] != 'department_clerk':
                raise HTTPException(403, 'Chỉ văn thư của phòng được chuyển nhiệm vụ mới xác nhận nhận.')
            if action in {'recall', 'cancel'}:
                if user['role'] not in CENTRAL:
                    raise HTTPException(403, 'Chỉ văn thư/quản trị được thu hồi hoặc hủy.')
                if task['status'] == 'cancelled':
                    raise ValueError('Công việc đã hủy.')
                if action == 'recall' and task['status'] in {'draft', 'completed'}:
                    raise ValueError('Không thể thu hồi công việc ở trạng thái hiện tại.')
                status = 'draft' if action == 'recall' else 'cancelled'
                db.execute('UPDATE tasks SET status=?,department_id=NULL,assignee_id=NULL,version=version+1,updated_at=? WHERE id=?',
                           (status, now(), task_id))
            else:
                transitions = {'receive': ({'awaiting_receipt'}, 'dispatched'),
                               'start': ({'assigned', 'returned'}, 'in_progress'),
                               'submit': ({'in_progress'}, 'submitted'),
                               'approve': ({'submitted'}, 'completed'), 'return': ({'submitted'}, 'returned')}
                if action not in transitions or task['status'] not in transitions[action][0]:
                    raise ValueError('Bước xử lý không phù hợp trạng thái công việc.')
                if action in {'approve', 'return'} and user['role'] not in CENTRAL | {'manager'}:
                    raise HTTPException(403, 'Trưởng phòng/văn thư nghiệm thu hoặc yêu cầu bổ sung.')
                if action in {'start', 'submit'} and user['id'] != task['assignee_id']:
                    raise HTTPException(403, 'Chuyên viên được phân công thực hiện bước này.')
                db.execute('UPDATE tasks SET status=?,version=version+1,updated_at=? WHERE id=?',
                           (transitions[action][1], now(), task_id))
            store.event(db, user, 'task_' + action, task['document_id'], task_id, payload.note, {'previous_status': task['status']})
        return {'ok': True}

    @app.get('/api/documents/{doc_id}/history')
    def history(doc_id: str, user=Depends(current)):
        with store.connect() as db:
            store.document(db, user, doc_id)
            visible = {t['id'] for t in store.tasks(db, user, doc_id)}
            rows = db.execute('SELECT e.*,u.display_name AS actor_name FROM events e JOIN users u ON u.id=e.actor_id '
                              'WHERE document_id=? ORDER BY e.id DESC', (doc_id,)).fetchall()
            return [dict(r) for r in rows if user['role'] in CENTRAL or r['task_id'] in visible]

    @app.get('/api/dashboard')
    def dashboard(user=Depends(current)):
        with store.connect() as db:
            tasks = [t for t in store.tasks(db, user) if t['status'] != 'cancelled']
            docs = db.execute('SELECT COUNT(*) FROM documents').fetchone()[0] if user['role'] in CENTRAL else len({t['document_id'] for t in tasks})
            return dict(documents=docs, tasks=len(tasks), pending=sum(t['status'] in {'draft', 'awaiting_receipt', 'dispatched', 'assigned'} for t in tasks),
                        awaiting_receipt=sum(t['status'] == 'awaiting_receipt' for t in tasks),
                        in_progress=sum(t['status'] in {'in_progress', 'returned'} for t in tasks),
                        submitted=sum(t['status'] == 'submitted' for t in tasks), completed=sum(t['status'] == 'completed' for t in tasks),
                        overdue=sum(bool(t['due_date'] and t['due_date'] < today() and t['status'] != 'completed') for t in tasks))

    if (frontend / 'assets').is_dir():
        app.mount('/assets', StaticFiles(directory=frontend / 'assets'), name='assets')

    @app.get('/')
    def index():
        if not (frontend / 'index.html').is_file():
            return JSONResponse({'detail': 'Frontend chưa build. Chạy npm install và npm run build tại apps/govdoc/frontend.'}, 503)
        return FileResponse(frontend / 'index.html')

    return app
