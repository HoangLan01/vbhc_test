"""Backend nghiệp vụ độc lập: văn bản đến, công việc, đơn vị và người xử lý."""
import base64
import hashlib
import json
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
        if user['role'] == 'manager':
            return task['department_id'] == user['department_id']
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


def create_app(data_dir=None, frontend_dir=None, ai=None):
    store = Database(data_dir or ROOT / 'data/operational')
    frontend = Path(frontend_dir or ROOT / 'apps/govdoc/frontend/dist')
    app = FastAPI(title='SF2026 · Điều hành văn bản', docs_url='/api/docs', openapi_url='/api/openapi.json', redoc_url=None)
    app.state.store = store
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
        if payload.role not in CENTRAL | {'manager', 'staff'}:
            raise ValueError('Vai trò không hợp lệ.')
        with store.connect(write=True) as db:
            if payload.department_id:
                store.department(db, payload.department_id)
            if payload.role in {'manager', 'staff'} and not payload.department_id:
                raise ValueError('Cần chọn phòng cho trưởng phòng/chuyên viên.')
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
                result.append({k: row[k] for k in ('id', 'title', 'number', 'issuer', 'issued_date', 'urgency', 'filename', 'parse_error', 'created_at')} |
                              dict(task_count=len(relevant), completed=sum(t['status'] == 'completed' for t in relevant),
                                   pending=sum(t['status'] == 'draft' for t in relevant)))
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
            blocks = read_document(path, payload.ocr)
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
        return {'id': identifier, 'parse_error': error}

    @app.get('/api/documents/{doc_id}')
    def document(doc_id: str, user=Depends(current)):
        with store.connect() as db:
            doc = store.document(db, user, doc_id)
            doc['blocks'] = json.loads(doc.pop('blocks_json'))
            doc.pop('source_path')
            doc['tasks'] = store.tasks(db, user, doc_id)
            doc['analysis'] = dict(row) if (row := db.execute('SELECT id,method,created_at FROM analyses WHERE document_id=?', (doc_id,)).fetchone()) else None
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
        with store.connect(write=True) as db:
            doc = store.document(db, user, doc_id)
            if source_reserved(doc['source_sha256'],app.state.holdout_reservation_path):
                raise HTTPException(409,'Tài liệu đang được giữ riêng cho holdout nghiên cứu; chỉ xử lý thủ công, chưa chạy AI.')
            if db.execute('SELECT 1 FROM analyses WHERE document_id=?', (doc_id,)).fetchone():
                raise HTTPException(409, 'Đã có kết quả đề xuất; không tạo trùng công việc.')
            blocks = json.loads(doc['blocks_json'])
            if not blocks:
                raise ValueError('Chưa có nội dung đã đọc. Bạn vẫn có thể tạo công việc thủ công từ bản gốc.')
            result = app.state.ai.analyze(blocks)
            candidates = result['tasks']
            method = result['method']
            db.execute('INSERT INTO analyses VALUES(?,?,?,?,?)',
                       (uuid.uuid4().hex, doc_id, method,
                        json.dumps(candidates if method=='local_rules_v1' else result, ensure_ascii=False), now()))
            for candidate in candidates:
                store.add_task(db, user, doc_id, TaskInput(**candidate), 'machine_proposal')
            store.event(db, user, 'analysis_requested', doc_id, detail={'method': method, 'candidates': len(candidates)})
            return {'created_tasks': len(candidates), 'method': method}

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
            db.execute("UPDATE tasks SET department_id=?,status='dispatched',assignee_id=NULL,version=version+1,updated_at=? WHERE id=?",
                       (payload.department_id, now(), task_id))
            store.event(db, user, 'task_dispatched', task['document_id'], task_id, payload.note,
                        {'department_id': payload.department_id, 'decision_type': 'human_assignment', 'suggestion_id': payload.suggestion_id})
        return {'ok': True}

    @app.get('/api/tasks/{task_id}/routing-suggestions')
    def routing_suggestions(task_id: str, user=Depends(central)):
        with store.connect() as db:
            task = store.task(db, user, task_id)
            deps = [dict(r) for r in db.execute('SELECT * FROM departments')]
            return app.state.ai.route(task, deps, today())

    @app.post('/api/tasks/{task_id}/routing-suggestions')
    def save_routing_suggestions(task_id: str, user=Depends(central)):
        with store.connect(write=True) as db:
            task = store.task(db, user, task_id)
            deps = [dict(r) for r in db.execute('SELECT * FROM departments')]
            result = app.state.ai.route(task, deps, today())
            result['department_config_sha256'] = digest(json.dumps(deps,sort_keys=True,ensure_ascii=False))
            identifier = uuid.uuid4().hex
            db.execute('INSERT INTO task_ai_suggestions VALUES(?,?,?,?,?)',
                       (identifier,task_id,task['version'],json.dumps(result,ensure_ascii=False),now()))
            store.event(db,user,'routing_suggested',task['document_id'],task_id,
                        detail={'suggestion_id':identifier,'method':result['method'],'abstain':result['abstain']})
            return dict(result,suggestion_id=identifier)

    @app.post('/api/tasks/{task_id}/assign')
    def assign(task_id: str, payload: Assign, user=Depends(current)):
        if user['role'] not in CENTRAL | {'manager'}:
            raise HTTPException(403, 'Không có quyền phân công.')
        with store.connect(write=True) as db:
            task = store.task(db, user, task_id, payload.version)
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
                transitions = {'start': ({'assigned', 'returned'}, 'in_progress'),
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
            return dict(documents=docs, tasks=len(tasks), pending=sum(t['status'] in {'draft', 'dispatched', 'assigned'} for t in tasks),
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
