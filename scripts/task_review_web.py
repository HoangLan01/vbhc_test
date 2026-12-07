"""Cổng xử lý văn bản cục bộ: xác thực, phân quyền và workflow từng nhiệm vụ."""
import argparse
import base64
import hashlib
import json
import re
import secrets
import sqlite3
import sys
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import contextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

import task_workbench_core as wb

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'web'
CENTRAL = {'admin', 'clerk'}
ROLES = CENTRAL | {'manager', 'staff'}
COOKIE = 'sf_session'


class Payload(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Credentials(Payload):
    username: str = Field(min_length=3, max_length=64, pattern=r'^[a-zA-Z0-9_.-]+$')
    password: str = Field(min_length=12, max_length=128)


class NewUser(Credentials):
    display_name: str = Field(min_length=1, max_length=100)
    role: str
    unit_id: str = ''


class NewSession(Payload):
    document_id: str
    preview_draft: bool = True


class Upload(Payload):
    filename: str = Field(max_length=200)
    content_base64: str = Field(max_length=28_000_000)
    ocr: bool = False
    preview_draft: bool = True


class TaskAction(Payload):
    revision: int = Field(ge=0)
    action: str
    task_id: str = ''
    task_ids: list[str] = Field(default_factory=list, max_length=100)
    fields: dict[str, str] = Field(default_factory=dict)
    segment_ids: list[str] = Field(default_factory=list, max_length=1000)
    texts: list[str] = Field(default_factory=list, max_length=100)
    rationale: str = Field(min_length=1, max_length=4000)
    as_of: str = ''
    unit_id: str = ''


class Assignment(Payload):
    revision: int
    assignment_version: int = 0
    user_id: int
    rationale: str = Field(min_length=1, max_length=4000)


class Progress(Payload):
    version: int
    status: str
    note: str = Field(min_length=1, max_length=4000)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return salt + ':' + key


def public_user(row):
    return {k: row[k] for k in ('id', 'username', 'display_name', 'role', 'unit_id')}


def fingerprint(task):
    """Tự hủy hiệu lực giao việc khi nguồn, nội dung hoặc quyết định thay đổi."""
    fields = {k: task[k] for k in ('fields', 'member_segment_ids', 'routing_decision', 'lifecycle', 'extraction_status')}
    return digest(json.dumps(fields, sort_keys=True, ensure_ascii=False))


class Store:
    def __init__(self, root):
        self.root = root.resolve()
        self.path = self.root / 'data/annotations/govdoc_web/app.sqlite3'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.failures = defaultdict(deque)
        with self.db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL, password TEXT NOT NULL,
                    role TEXT NOT NULL, unit_id TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS logins (
                    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL,
                    csrf TEXT NOT NULL, expires REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS assignments (
                    session_id TEXT NOT NULL, task_id TEXT NOT NULL,
                    user_id INTEGER NOT NULL, fingerprint TEXT NOT NULL,
                    status TEXT NOT NULL, version INTEGER NOT NULL,
                    note TEXT NOT NULL, updated_utc TEXT NOT NULL,
                    PRIMARY KEY(session_id, task_id));
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY, utc TEXT NOT NULL, actor_id INTEGER NOT NULL,
                    action TEXT NOT NULL, session_id TEXT NOT NULL,
                    task_id TEXT NOT NULL, detail TEXT NOT NULL);
                CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
                    BEGIN SELECT RAISE(ABORT, 'append only'); END;
                CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
                    BEGIN SELECT RAISE(ABORT, 'append only'); END;
            ''')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def event(self, db, actor, action, sid='', tid='', detail=None):
        db.execute('INSERT INTO events(utc,actor_id,action,session_id,task_id,detail) VALUES(?,?,?,?,?,?)',
                   (wb.now(), actor, action, sid, tid, json.dumps(detail or {}, ensure_ascii=False)))

    def session(self, sid):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', sid):
            raise HTTPException(404, 'Không tìm thấy phiên.')
        parent = self.root / 'data/annotations/task_workbench'
        path = (parent / sid).resolve()
        if not path.is_relative_to(parent.resolve()) or not (path / 'review.json').is_file():
            raise HTTPException(404, 'Không tìm thấy phiên.')
        s = wb.Session(path, self.root)
        # Split luôn được kiểm tra trực tiếp; không tin metadata do trình duyệt gửi.
        splits = {r['document_id']: r['split'] for r in wb.io.read_csv_rows(
            self.root / 'data/splits/batch_01_unit_split.csv')[1]}
        meta = json.loads((path / 'session_manifest.json').read_text(encoding='utf-8'))
        if meta.get('scope') != 'LOCAL_OPERATIONAL_UPLOAD_NOT_GOLD':
            if splits.get(s.state['document_id']) not in {'train', 'dev'}:
                raise HTTPException(403, 'Tài liệu nằm ngoài tập phát triển.')
        else:
            # Không cho tải lại nguyên bản TEST dưới dạng tài liệu vận hành.
            self.reject_test_hash(meta['source_sha256'])
        return s

    def reject_test_hash(self, source_hash):
        splits = {r['document_id']: r['split'] for r in wb.io.read_csv_rows(
            self.root / 'data/splits/batch_01_unit_split.csv')[1]}
        docs = wb.io.read_csv_rows(self.root / 'data/processed/documents_manifest.csv')[1]
        blocked_families = {r.get('family_id') for r in docs if splits.get(r['document_id']) == 'test'} - {'', None}
        if any(r['file_sha256'] == source_hash and (splits.get(r['document_id']) == 'test'
               or r.get('family_id') in blocked_families) for r in docs):
            raise HTTPException(403, 'Bản nguồn thuộc TEST/nhóm TEST đã khóa; không mở trong cổng phát triển.')

    def assignment(self, sid, task):
        with self.db() as db:
            row = db.execute('SELECT a.*,u.display_name FROM assignments a JOIN users u ON u.id=a.user_id '
                             'WHERE session_id=? AND task_id=?', (sid, task['task_id'])).fetchone()
        return dict(row) if row and row['fingerprint'] == fingerprint(task) else None

    def visible(self, user, sid, task):
        if task['lifecycle'] != 'active':
            return False
        if user['role'] in CENTRAL:
            return True
        decision = task.get('routing_decision') or {}
        if user['role'] == 'manager':
            return bool(user['unit_id']) and decision.get('final_unit') == user['unit_id']
        assignment = self.assignment(sid, task)
        return bool(assignment and assignment['user_id'] == user['id'])

    def view(self, user, sid, session):
        tasks = [dict(t, assignment=self.assignment(sid, t)) for t in session.active() if self.visible(user, sid, t)]
        if user['role'] not in CENTRAL and not tasks:
            raise HTTPException(404, 'Không có nhiệm vụ được phép xem.')
        meta = json.loads((session.path / 'session_manifest.json').read_text(encoding='utf-8'))
        return dict(session_id=sid, document_id=session.state['document_id'], revision=session.state['revision'],
                    title=Path(meta['source_filename']).name, tasks=tasks, segments=session.segments,
                    units=[{k: u.get(k) for k in ('unit_id', 'unit_name', 'authority_source', 'valid_from', 'valid_to')}
                           for u in session.config['units']],
                    preview_only=not session.config.get('confirmed'), research_status=session.state['research_status'],
                    journal=session.state['journal'] if user['role'] in CENTRAL else [])

    def upload(self, payload):
        """Nhập tài liệu vận hành riêng, không sửa corpus, split hoặc nhãn nghiên cứu."""
        suffix = Path(payload.filename).suffix.lower()
        if suffix not in {'.pdf', '.docx', '.txt'}:
            raise ValueError('Chỉ nhận PDF, DOCX hoặc TXT UTF-8.')
        try:
            content = base64.b64decode(payload.content_base64, validate=True)
        except ValueError as exc:
            raise ValueError('Nội dung tải lên không hợp lệ.') from exc
        if not content or len(content) > 20_000_000:
            raise ValueError('Tài liệu phải có nội dung và không quá 20 MB.')
        source_hash = hashlib.sha256(content).hexdigest()
        self.reject_test_hash(source_hash)
        cfg_path = self.root / ('config/units_DRAFT_REVIEW.json' if payload.preview_draft else 'config/units.json')
        config = json.loads(cfg_path.read_text(encoding='utf-8'))
        wb.validate_config(config, self.root)
        if not payload.preview_draft and not config.get('confirmed'):
            raise ValueError('Cấu hình phòng chưa được xác nhận.')
        sid = time.strftime('%Y%m%d_%H%M%S', time.gmtime()) + '_' + uuid.uuid4().hex[:8]
        path = self.root / 'data/annotations/task_workbench' / sid
        path.mkdir(parents=True)
        source = path / ('source' + suffix)
        source.write_bytes(content)
        import workflow
        blocks = workflow.segments_of_file(source, payload.ocr)
        if not blocks:
            raise ValueError('Chưa đọc được nội dung. PDF scan có thể cần bật OCR; bản tải vẫn được giữ tại phiên.')
        document_id = 'LOCAL_' + source_hash[:20]
        segments = [dict(document_id=document_id, segment_id=f'{document_id}_S{i:05d}',
                         source_location=loc, segment_text=text) for i, (loc, text) in enumerate(blocks, 1)]
        tasks = wb.propose(segments)
        wb.io.write_csv_atomic(path / 'source_segments.csv', list(segments[0]), segments)
        wb.io.write_json_atomic(path / 'units_snapshot.json', config)
        wb.io.write_json_atomic(path / 'predictions.json', dict(method=wb.VERSION, tasks=tasks,
                                    research_status='MACHINE_PROPOSALS_NOT_GOLD'))
        wb.io.write_json_atomic(path / 'session_manifest.json', dict(document_id=document_id,
            source_sha256=source_hash, source_filename=Path(payload.filename).name, source_snapshot=source.name,
            split_sha256=wb.io.sha256(self.root / 'data/splits/batch_01_unit_split.csv'),
            config_sha256=wb.io.sha256(cfg_path), method=wb.VERSION, runner_sha256=wb.io.sha256(Path(__file__)),
            created_utc=wb.now(), scope='LOCAL_OPERATIONAL_UPLOAD_NOT_GOLD'))
        artifacts = ['source_segments.csv', 'predictions.json', 'units_snapshot.json', 'session_manifest.json', source.name]
        wb.io.write_json_atomic(path / 'review.json', dict(schema_version=1, document_id=document_id, tasks=tasks,
            revision=0, journal=[], immutable_hashes={p: wb.io.sha256(path / p) for p in artifacts},
            research_status='REVIEW_WORKBENCH_NOT_GOLD'))
        return path


def create_app(root=ROOT):
    store = Store(root)
    app = FastAPI(title='SF2026 · Cổng xử lý văn bản', docs_url=None, redoc_url=None, openapi_url=None)
    app.state.store = store

    @app.middleware('http')
    async def local_boundary(request, call_next):
        host = request.url.hostname
        if host not in {'127.0.0.1', 'localhost', 'testserver'}:
            return JSONResponse({'detail': 'Cổng này chỉ hỗ trợ chạy cục bộ.'}, status_code=403)
        origin = request.headers.get('origin')
        if origin and origin != f'{request.url.scheme}://{request.url.netloc}':
            return JSONResponse({'detail': 'Nguồn yêu cầu không hợp lệ.'}, status_code=403)
        if int(request.headers.get('content-length', '0')) > 28_100_000:
            return JSONResponse({'detail': 'Yêu cầu quá lớn.'}, status_code=413)
        response = await call_next(request)
        response.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
            'Referrer-Policy': 'same-origin', 'X-Frame-Options': 'SAMEORIGIN',
            'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self'; "
                                       "img-src 'self' data:; frame-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'"})
        return response

    @app.exception_handler(ValueError)
    async def bad_input(request, exc):
        return JSONResponse({'detail': str(exc)}, status_code=400)

    @app.exception_handler(OSError)
    async def missing_artifact(request, exc):
        return JSONResponse({'detail': 'Không đọc/ghi được artifact cục bộ. Kiểm tra file nguồn và quyền truy cập.'}, status_code=409)

    def current(request: Request):
        token = request.cookies.get(COOKIE, '')
        with store.db() as db:
            row = db.execute('SELECT u.*,l.csrf FROM logins l JOIN users u ON u.id=l.user_id '
                             'WHERE l.token_hash=? AND l.expires>?', (digest(token), time.time())).fetchone()
        if not row:
            raise HTTPException(401, 'Vui lòng đăng nhập.')
        if request.method not in {'GET', 'HEAD'} and not secrets.compare_digest(request.headers.get('x-csrf-token', ''), row['csrf']):
            raise HTTPException(403, 'Phiên bảo vệ đã hết hạn. Tải lại trang.')
        return dict(row)

    def central(user=Depends(current)):
        if user['role'] not in CENTRAL:
            raise HTTPException(403, 'Chỉ văn thư hoặc quản trị được duyệt nguồn và phân luồng.')
        return user

    def admin(user=Depends(current)):
        if user['role'] != 'admin':
            raise HTTPException(403, 'Cần quyền quản trị.')
        return user

    def issue_login(db, user):
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        db.execute('DELETE FROM logins WHERE expires<?', (time.time(),))
        db.execute('INSERT INTO logins VALUES(?,?,?,?)', (digest(token), user['id'], csrf, time.time() + 28800))
        response = JSONResponse(dict(user=public_user(user), csrf=csrf))
        response.set_cookie(COOKIE, token, httponly=True, samesite='strict', max_age=28800)
        return response

    @app.get('/api/setup')
    def setup():
        with store.db() as db:
            return {'needs_setup': db.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 0}

    @app.post('/api/setup')
    def bootstrap(payload: Credentials):
        with store.lock, store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT COUNT(*) FROM users').fetchone()[0]:
                raise HTTPException(409, 'Quản trị đã được tạo.')
            db.execute('INSERT INTO users(username,display_name,password,role,unit_id) VALUES(?,?,?,?,?)',
                       (payload.username.lower(), 'Quản trị', password_hash(payload.password), 'admin', ''))
            user = db.execute('SELECT * FROM users').fetchone()
            store.event(db, user['id'], 'bootstrap_admin')
            return issue_login(db, user)

    @app.post('/api/login')
    def login(payload: Credentials, request: Request):
        key = request.client.host if request.client else 'local'
        with store.lock:
            attempts = store.failures[key]
            while attempts and attempts[0] < time.time() - 300:
                attempts.popleft()
            if len(attempts) >= 10:
                raise HTTPException(429, 'Quá nhiều lần đăng nhập sai. Thử lại sau 5 phút.')
            with store.db() as db:
                user = db.execute('SELECT * FROM users WHERE username=?', (payload.username.lower(),)).fetchone()
                saved = user['password'] if user else password_hash('dummy-password-value', '00' * 16)
                if not secrets.compare_digest(password_hash(payload.password, saved.split(':')[0]), saved) or not user:
                    attempts.append(time.time())
                    raise HTTPException(401, 'Tên đăng nhập hoặc mật khẩu không đúng.')
                attempts.clear()
                store.event(db, user['id'], 'login')
                return issue_login(db, user)

    @app.get('/api/me')
    def me(user=Depends(current)):
        return dict(user=public_user(user), csrf=user['csrf'])

    @app.post('/api/logout')
    def logout(request: Request, user=Depends(current)):
        with store.db() as db:
            db.execute('DELETE FROM logins WHERE token_hash=?', (digest(request.cookies.get(COOKIE, '')),))
            store.event(db, user['id'], 'logout')
        response = JSONResponse({'ok': True})
        response.delete_cookie(COOKIE)
        return response

    @app.get('/api/users')
    def users(user=Depends(current)):
        if user['role'] == 'staff':
            return [public_user(user)]
        with store.db() as db:
            rows = db.execute('SELECT * FROM users ORDER BY display_name').fetchall()
        return [public_user(r) for r in rows if user['role'] in CENTRAL or r['unit_id'] == user['unit_id']]

    @app.post('/api/users')
    def add_user(payload: NewUser, user=Depends(admin)):
        if payload.role not in ROLES:
            raise ValueError('Vai trò không hợp lệ.')
        if payload.role not in CENTRAL and not payload.unit_id:
            raise ValueError('Trưởng phòng và chuyên viên phải thuộc một phòng.')
        if payload.unit_id:
            known = set()
            for name in ['units.json', 'units_DRAFT_REVIEW.json']:
                cfg = store.root / 'config' / name
                if cfg.is_file():
                    known.update(u['unit_id'] for u in json.loads(cfg.read_text(encoding='utf-8')).get('units', []))
            if payload.unit_id not in known:
                raise ValueError('Mã phòng không có trong danh mục.')
        try:
            with store.db() as db:
                db.execute('INSERT INTO users(username,display_name,password,role,unit_id) VALUES(?,?,?,?,?)',
                           (payload.username.lower(), payload.display_name.strip(), password_hash(payload.password), payload.role, payload.unit_id))
                store.event(db, user['id'], 'create_user', detail={'username': payload.username, 'role': payload.role})
        except sqlite3.IntegrityError as exc:
            raise ValueError('Tên đăng nhập đã tồn tại.') from exc
        return {'ok': True}

    @app.get('/api/units')
    def units(user=Depends(current)):
        catalog = {}
        for name in ['units_DRAFT_REVIEW.json', 'units.json']:
            path = store.root / 'config' / name
            if path.is_file():
                cfg = json.loads(path.read_text(encoding='utf-8'))
                catalog.update({u['unit_id']: {'unit_id': u['unit_id'], 'unit_name': u['unit_name']}
                                for u in cfg.get('units', [])})
        return list(catalog.values())

    @app.get('/api/documents')
    def documents(user=Depends(central)):
        return [dict(document_id=d['document_id'], title=Path(d['filename']).name, doc_date=d.get('doc_date', ''))
                for d in wb.allowed_documents(store.root)]

    @app.get('/api/sessions')
    def sessions(user=Depends(current)):
        result = []
        parent = store.root / 'data/annotations/task_workbench'
        for path in sorted(parent.glob('*/review.json'), reverse=True):
            sid = path.parent.name
            try:
                view = store.view(user, sid, store.session(sid))
                result.append({k: view[k] for k in ('session_id', 'document_id', 'title', 'revision', 'preview_only')} |
                              dict(task_count=len(view['tasks']), reviewed=sum(t['extraction_status'] == 'reviewed' for t in view['tasks'])))
            except HTTPException as exc:
                if exc.status_code not in {403, 404}:
                    raise
            except (ValueError, OSError):
                # Không nuốt lỗi artifact: văn thư nhận mục lỗi, không lộ nguồn cho phòng khác.
                if user['role'] in CENTRAL:
                    result.append(dict(session_id=sid, error='Artifact/split/cấu hình cần kiểm tra; phiên bị khóa.'))
        return result

    @app.post('/api/sessions')
    def new_session(payload: NewSession, user=Depends(central)):
        with store.lock:
            cfg = store.root / ('config/units_DRAFT_REVIEW.json' if payload.preview_draft else 'config/units.json')
            path = wb.prepare_session(payload.document_id, cfg, payload.preview_draft, store.root)
            with store.db() as db:
                store.event(db, user['id'], 'create_session', path.name)
            return {'session_id': path.name}

    @app.post('/api/uploads')
    def upload(payload: Upload, user=Depends(central)):
        with store.lock:
            path = store.upload(payload)
            with store.db() as db:
                store.event(db, user['id'], 'upload_session', path.name)
            return {'session_id': path.name}

    @app.get('/api/sessions/{sid}')
    def get_session(sid: str, user=Depends(current)):
        with store.lock:
            return store.view(user, sid, store.session(sid))

    @app.get('/api/sessions/{sid}/source')
    def source(sid: str, user=Depends(current)):
        s = store.session(sid)
        store.view(user, sid, s)
        meta = json.loads((s.path / 'session_manifest.json').read_text(encoding='utf-8'))
        path = (s.path / meta['source_snapshot']).resolve()
        if not path.is_relative_to(s.path) or path.suffix.lower() not in {'.pdf', '.docx', '.txt'}:
            raise HTTPException(403, 'Nguồn không hợp lệ.')
        return FileResponse(path, filename='source' + path.suffix, content_disposition_type='inline')

    @app.post('/api/sessions/{sid}/actions')
    def action(sid: str, payload: TaskAction, user=Depends(central)):
        with store.lock:
            s = store.session(sid)
            lock = wb.io.acquire_lock(s.state_path)
            try:
                s = store.session(sid)
                if payload.revision != s.state['revision']:
                    raise HTTPException(409, 'Phiên đã thay đổi. Tải lại trước khi lưu.')
                who, why, tid = user['username'], payload.rationale, payload.task_id
                if not why.strip():
                    raise ValueError('Cần lý do thao tác.')
                if payload.action in {'edit', 'confirm'}:
                    s.edit(tid, payload.fields, payload.segment_ids, who, why, payload.action == 'confirm')
                elif payload.action == 'add':
                    s.add(payload.texts, payload.segment_ids, who, why)
                elif payload.action == 'split':
                    s.split(tid, payload.texts, who, why)
                elif payload.action == 'merge':
                    s.merge(payload.task_ids, '\n'.join(payload.texts), who, why)
                elif payload.action == 'delete':
                    s.delete(payload.task_ids, who, why)
                elif payload.action == 'suggest_route':
                    s.suggest_route(tid, payload.as_of, who, why)
                elif payload.action == 'decide_route':
                    s.decide_route(tid, payload.unit_id, who, why)
                else:
                    raise ValueError('Thao tác chưa được hỗ trợ.')
                return store.view(user, sid, s)
            except StopIteration as exc:
                raise HTTPException(404, 'Nhiệm vụ không còn hoạt động.') from exc
            finally:
                wb.io.release_lock(lock)

    @app.post('/api/sessions/{sid}/tasks/{tid}/assign')
    def assign(sid: str, tid: str, payload: Assignment, user=Depends(current)):
        if user['role'] not in CENTRAL | {'manager'}:
            raise HTTPException(403, 'Không có quyền giao việc.')
        with store.lock:
            s = store.session(sid)
            lock = wb.io.acquire_lock(s.state_path)
            try:
                s = store.session(sid)
                if payload.revision != s.state['revision']:
                    raise HTTPException(409, 'Phiên đã thay đổi. Tải lại trước khi giao việc.')
                task = next((t for t in s.active() if t['task_id'] == tid), None)
                if not task or not store.visible(user, sid, task):
                    raise HTTPException(404, 'Không có nhiệm vụ được phép giao.')
                unit = (task.get('routing_decision') or {}).get('final_unit')
                if not unit or task['extraction_status'] != 'reviewed':
                    raise ValueError('Chỉ giao việc sau quyết định phòng chính thức; dự thảo chỉ được lưu tạm.')
                if not payload.rationale.strip():
                    raise ValueError('Cần lý do giao việc.')
                with store.db() as db:
                    person = db.execute('SELECT * FROM users WHERE id=?', (payload.user_id,)).fetchone()
                    if not person or person['role'] != 'staff' or person['unit_id'] != unit:
                        raise ValueError('Chọn chuyên viên thuộc đúng phòng đã xác nhận.')
                    old = db.execute('SELECT version,fingerprint FROM assignments WHERE session_id=? AND task_id=?', (sid, tid)).fetchone()
                    active_version = old['version'] if old and old['fingerprint'] == fingerprint(task) else 0
                    if payload.assignment_version != active_version:
                        raise HTTPException(409, 'Phân công đã thay đổi. Tải lại trước khi giao lại.')
                    db.execute('INSERT OR REPLACE INTO assignments VALUES(?,?,?,?,?,?,?,?)',
                        (sid, tid, payload.user_id, fingerprint(task), 'assigned', old['version'] + 1 if old else 1,
                         payload.rationale, wb.now()))
                    store.event(db, user['id'], 'assign', sid, tid, {'user_id': payload.user_id, 'rationale': payload.rationale})
                return {'ok': True}
            finally:
                wb.io.release_lock(lock)

    @app.post('/api/sessions/{sid}/tasks/{tid}/progress')
    def progress(sid: str, tid: str, payload: Progress, user=Depends(current)):
        with store.lock, store.db() as db:
            s = store.session(sid)
            task = next((t for t in s.active() if t['task_id'] == tid), None)
            assignment = store.assignment(sid, task) if task else None
            if not assignment or not store.visible(user, sid, task) or (user['role'] == 'staff' and assignment['user_id'] != user['id']):
                raise HTTPException(404, 'Không có nhiệm vụ được phép cập nhật.')
            transitions = {'assigned': {'in_progress'}, 'in_progress': {'submitted'}, 'returned': {'in_progress'},
                           'submitted': {'completed', 'returned'}, 'completed': set()}
            if payload.status not in transitions.get(assignment['status'], set()):
                raise ValueError('Bước chuyển trạng thái không hợp lệ.')
            if payload.status in {'completed', 'returned'} and user['role'] not in CENTRAL | {'manager'}:
                raise HTTPException(403, 'Trưởng phòng hoặc văn thư nghiệm thu/trả lại.')
            if not payload.note.strip():
                raise ValueError('Cần ghi chú tiến độ.')
            cursor = db.execute('UPDATE assignments SET status=?,note=?,updated_utc=?,version=version+1 '
                'WHERE session_id=? AND task_id=? AND version=?',
                (payload.status, payload.note, wb.now(), sid, tid, payload.version))
            if not cursor.rowcount:
                raise HTTPException(409, 'Tiến độ đã thay đổi. Tải lại trang.')
            store.event(db, user['id'], 'progress', sid, tid, {'status': payload.status, 'note': payload.note})
            return {'ok': True}

    @app.get('/api/sessions/{sid}/export')
    def export(sid: str, user=Depends(current)):
        s = store.session(sid)
        view = store.view(user, sid, s)
        return JSONResponse(view | dict(research_status='WORKBENCH_EXPORT_NOT_GOLD'),
            headers={'Content-Disposition': f'attachment; filename="{sid}.json"'})

    @app.get('/api/sessions/{sid}/audit')
    def audit(sid: str, user=Depends(current)):
        s = store.session(sid)
        view = store.view(user, sid, s)
        allowed = {t['task_id'] for t in view['tasks']}
        with store.db() as db:
            rows = db.execute('SELECT e.*,u.display_name FROM events e JOIN users u ON u.id=e.actor_id '
                              'WHERE session_id=? ORDER BY e.id DESC', (sid,)).fetchall()
        return dict(task_events=view['journal'], workflow_events=[dict(r) for r in rows
                    if user['role'] in CENTRAL or r['task_id'] in allowed])

    app.mount('/assets', StaticFiles(directory=ASSETS), name='assets')

    @app.get('/')
    def index():
        return FileResponse(ASSETS / 'index.html')

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    import uvicorn
    print(f'Cổng xử lý văn bản: http://127.0.0.1:{args.port}')
    uvicorn.run(create_app(), host='127.0.0.1', port=args.port)


if __name__ == '__main__':
    main()
