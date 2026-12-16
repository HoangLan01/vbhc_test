"""Duyệt cặp gần trùng cục bộ; giữ nguyên metadata, snapshot, gold và split."""
import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import review_manifest_metadata as io

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BATCH = ROOT / 'data/annotations/research_refresh/20261207_074912_493f94d5'
CANDIDATE_FIELDS = ['document_id_a', 'document_id_b', 'reason', 'jaccard', 'containment']
IDENTITY_FIELDS = ['pair_id', *CANDIDATE_FIELDS, 'file_sha256_a', 'file_sha256_b']
FIELDS = [*IDENTITY_FIELDS, 'decision', 'review_status', 'reviewer_id', 'review_notes',
          'source_checked', 'reviewed_at', 'research_status']
FINAL = {'same_group', 'different_group'}
DECISIONS = {'': 'Chưa chọn', 'same_group': 'Cùng nhóm',
             'different_group': 'Khác nhóm', 'needs_source_check': 'Cần xem lại'}
REASONS = [
    'Cùng mẫu và nội dung cốt lõi; cần giữ cùng tập để tránh rò rỉ.',
    'Bản sửa hoặc các đợt của cùng văn bản; cần giữ cùng nhóm.',
    'Chỉ giống thể thức; nội dung nghiệp vụ độc lập.',
    'Cần kiểm tra thêm bản gốc hoặc căn cứ nhóm.',
]


def pair_id(row):
    key = json.dumps(sorted([row['document_id_a'], row['document_id_b']]), ensure_ascii=False)
    return 'PAIR_' + hashlib.sha256(key.encode('utf-8')).hexdigest()[:20]


def is_reviewed(row):
    return row['decision'] in FINAL and row['review_status'] in {'accepted', 'different'}


def validate_decisions(rows):
    """Không cho quyết định khác nhóm mâu thuẫn với chuỗi cùng nhóm đã chốt."""
    parent = {}

    def find(key):
        parent.setdefault(key, key)
        if parent[key] != key:
            parent[key] = find(parent[key])
        return parent[key]

    def union(a, b):
        parent[find(a)] = find(b)

    by_hash = {}
    for row in rows:
        decision = row['decision']
        if decision not in DECISIONS:
            raise ValueError('Quyết định chưa hợp lệ.')
        expected = {'same_group': 'accepted', 'different_group': 'different'}.get(decision, 'needs_review')
        if row['review_status'] not in {expected, 'needs_review'}:
            raise ValueError('Trạng thái không khớp quyết định đã lưu.')
        if is_reviewed(row):
            if any(not row[k].strip() for k in ['reviewer_id', 'review_notes', 'reviewed_at']):
                raise ValueError('Cần mã người duyệt và lý do trước khi chốt.')
            if row['source_checked'] != '1':
                raise ValueError('Cần xác nhận đã đối chiếu cả hai bản gốc.')
        for side in ['a', 'b']:
            key, digest = row['document_id_' + side], row['file_sha256_' + side]
            if digest in by_hash:
                union(key, by_hash[digest])
            by_hash[digest] = key
        if is_reviewed(row) and decision == 'same_group':
            union(row['document_id_a'], row['document_id_b'])
    for row in rows:
        if is_reviewed(row) and row['decision'] == 'different_group' and find(row['document_id_a']) == find(row['document_id_b']):
            raise ValueError('Mâu thuẫn tại ' + row['pair_id'] +
                             ': hai văn bản đã nối cùng nhóm qua quyết định khác hoặc trùng SHA-256. '
                             'Xem lại các cặp liên quan trước khi chốt.')


class PairSession:
    def __init__(self, batch=DEFAULT_BATCH, root=ROOT):
        self.root = Path(root).resolve()
        self.batch = Path(batch).resolve()
        if not self.batch.is_relative_to(self.root / 'data/annotations/research_refresh'):
            raise ValueError('Chỉ mở lô trong data/annotations/research_refresh.')
        self.path = self.batch / 'near_duplicate_decisions.csv'
        self.lock = None
        self.dependencies = {}

        def read_dependency(path):
            digest = io.sha256(path)
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError('Nguồn đã đổi trong lúc đọc; mở lại tool.')
            self.dependencies[path] = digest
            return data.decode('utf-8-sig')

        preparation = json.loads(read_dependency(self.batch / 'preparation_manifest.json'))
        candidate_path = self.batch / 'near_duplicate_review.csv'
        partition_path = self.batch / 'document_partition_proposal.csv'
        for path in [candidate_path, partition_path]:
            read_dependency(path)
            if self.dependencies[path] != preparation['output_hashes'][path.name]:
                raise ValueError('Snapshot chuẩn bị đã đổi: ' + path.name)
        manifest_path = self.root / 'data/processed/documents_manifest.csv'
        read_dependency(manifest_path)
        _, documents = io.read_csv_rows(manifest_path, required=True)
        self.documents = {r['document_id']: r for r in documents}
        if len(self.documents) != len(documents):
            raise ValueError('Manifest có document_id trùng.')
        _, partition = io.read_csv_rows(partition_path, required=True)
        self.partition = {r['document_id']: r for r in partition}
        reservation_path = self.root / 'data/splits/research_refresh_holdout_reservation.json'
        reservation = json.loads(read_dependency(reservation_path))
        if (self.root / reservation['batch']).resolve() != self.batch:
            raise ValueError('Lô không khớp reservation hiện hành.')
        self.reserved = {r['document_id']: r for r in reservation['reserved_documents']}
        for key, row in self.reserved.items():
            if key not in self.documents or self.documents[key]['file_sha256'] != row['file_sha256']:
                raise ValueError('Identity holdout không khớp reservation.')
        metadata_path = self.batch / 'holdout_metadata_gui_recovered.csv'
        self.metadata = {}
        if metadata_path.is_file():
            read_dependency(metadata_path)
            _, metadata = io.read_csv_rows(metadata_path, required=True)
            self.metadata = {r['document_id']: r for r in metadata}
            if len(self.metadata) != len(metadata) or set(self.metadata) != set(self.reserved):
                raise ValueError('Metadata holdout không khớp danh sách giữ riêng.')
            for row in metadata:
                doc = self.documents[row['document_id']]
                if any(row[k] != doc[k] for k in ['filename', 'file_sha256']):
                    raise ValueError('Identity metadata holdout đã đổi.')
        headers, candidates = io.read_csv_rows(candidate_path, required=True)
        io.require_columns(headers, [*CANDIDATE_FIELDS, 'review_status'], candidate_path.name)
        self.exposure_aliases = {}
        candidate_ids = {r['document_id_' + s] for r in candidates for s in ['a', 'b']}
        for key in candidate_ids - set(self.documents):
            # Node exposure vẫn giữ ID riêng; chỉ tái dùng bản gốc khi hash xác định duy nhất.
            if not re.fullmatch(r'EXPOSURE_[0-9a-f]{24}', key):
                raise ValueError('Cặp chứa document_id không có trong manifest.')
            aliases = [d for d in documents if d['file_sha256'].startswith(key.removeprefix('EXPOSURE_'))]
            if not aliases or len({d['file_sha256'] for d in aliases}) != 1:
                raise ValueError('Không tìm được bản gốc có hash duy nhất cho node exposure ' + key)
            alias = aliases[0]
            self.documents[key] = dict(alias, document_id=key, alias_document_id=alias['document_id'])
            self.exposure_aliases[key] = alias['document_id']
        self.original = {}
        self.source_issues = {}
        for candidate in candidates:
            row = dict.fromkeys(FIELDS, '')
            row.update({k: candidate[k] for k in CANDIDATE_FIELDS})
            row.update(pair_id=pair_id(candidate), review_status='needs_review',
                       research_status='HUMAN_PAIR_REVIEW_NOT_GOLD_NOT_FINAL_SPLIT')
            if row['document_id_a'] == row['document_id_b'] or row['pair_id'] in self.original:
                raise ValueError('Cặp trùng hoặc tự so với chính mình.')
            for side in ['a', 'b']:
                doc = self.documents[row['document_id_' + side]]
                row['file_sha256_' + side] = doc['file_sha256']
                try:
                    self.source(doc['document_id'])
                except ValueError:
                    # Một cặp thiếu nguồn không được chặn việc duyệt các cặp còn lại.
                    pass
            self.original[row['pair_id']] = row
        if not self.original:
            raise ValueError('Lô không có cặp gần trùng để duyệt.')
        self.headers = FIELDS
        self.rows = list(copy.deepcopy(self.original).values())
        self.expected_hash = None
        if self.path.exists():
            self.expected_hash = io.sha256(self.path)
            self.headers, self.rows = io.read_csv_rows(self.path, required=True)
            io.require_columns(self.headers, FIELDS, self.path.name)
            if io.sha256(self.path) != self.expected_hash:
                raise ValueError('Biểu đã đổi trong lúc đọc; mở lại tool.')
            keys = [r['pair_id'] for r in self.rows]
            if len(set(keys)) != len(keys) or set(keys) != set(self.original):
                raise ValueError('Biểu quyết định không đúng danh sách cặp ban đầu.')
            for row in self.rows:
                if any(row[k] != self.original[row['pair_id']][k] for k in IDENTITY_FIELDS):
                    raise ValueError('Identity/hash/cặp ứng viên bị sửa.')
        validate_decisions(self.rows)

    def source(self, document_id):
        doc = self.documents[document_id]
        path = (self.root / doc['filename']).resolve()
        if not path.is_relative_to(self.root) or not path.is_file() or io.sha256(path) != doc['file_sha256']:
            message = 'File nguồn thiếu hoặc sai SHA-256. Chỉ lưu Cần xem lại; khôi phục nguồn trước khi chốt cặp này.'
            self.source_issues[document_id] = message
            raise ValueError(message)
        self.source_issues.pop(document_id, None)
        return path

    def check_dependencies(self):
        if any(not p.is_file() or io.sha256(p) != digest for p, digest in self.dependencies.items()):
            raise ValueError('Metadata hoặc nguồn lô đã đổi. Đóng và mở lại tool trước khi lưu.')

    def open(self, force_unlock=False):
        self.lock = io.acquire_lock(self.path, force_unlock)
        try:
            self.check_dependencies()
            if self.expected_hash is None:
                if self.path.exists():
                    raise ValueError('Biểu đã được tạo ở nơi khác. Đóng và mở lại tool.')
                io.write_csv_atomic(self.path, self.headers, self.rows)
                self.expected_hash = io.sha256(self.path)
                io.append_audit(self.batch / 'near_duplicate_audit.jsonl', dict(
                    utc=datetime.now(timezone.utc).isoformat(), action='initialize_blank_review',
                    after_sha256=self.expected_hash, source_hashes={str(p.relative_to(self.root)): h
                                                                  for p, h in self.dependencies.items()}))
            elif io.sha256(self.path) != self.expected_hash:
                raise ValueError('Biểu đã đổi. Đóng và mở lại tool.')
        except Exception:
            self.close()
            raise

    def close(self):
        io.release_lock(self.lock)
        self.lock = None

    def progress(self):
        counts = Counter(r['decision'] for r in self.rows if is_reviewed(r))
        conflicts = 0
        for row in self.rows:
            a, b = [self.metadata.get(row['document_id_' + side], self.documents[row['document_id_' + side]])
                    for side in ['a', 'b']]
            if a.get('family_id') and b.get('family_id') and is_reviewed(row):
                conflicts += int((a['family_id'] == b['family_id']) != (row['decision'] == 'same_group'))
        done = sum(counts[k] for k in FINAL)
        return dict(total=len(self.rows), reviewed=done, pending=len(self.rows) - done,
                    same_group=counts['same_group'], different_group=counts['different_group'],
                    needs_source_check=sum(r['decision'] == 'needs_source_check' for r in self.rows),
                    holdout_pairs=sum(any(r['document_id_' + s] in self.reserved for s in ['a', 'b']) for r in self.rows),
                    exposure_alias_nodes=len(self.exposure_aliases),
                    source_blocked_pair_numbers=[i + 1 for i, r in enumerate(self.rows)
                                                 if any(r['document_id_' + s] in self.source_issues for s in ['a', 'b'])],
                    family_decisions_to_reconcile=conflicts, all_pairs_reviewed=done == len(self.rows),
                    final_holdout_ready=False)

    def save(self, index, decision, reviewer, notes, source_checked=False, finalize=True):
        if self.lock is None or not self.lock.is_file():
            raise ValueError('Chưa khóa phiên ghi biểu.')
        self.check_dependencies()
        if io.sha256(self.path) != self.expected_hash:
            raise ValueError('Biểu đã được sửa ở nơi khác. Đóng và mở lại tool.')
        if decision not in DECISIONS:
            raise ValueError('Quyết định chưa hợp lệ.')
        if finalize and decision not in FINAL:
            raise ValueError('Chọn Cùng nhóm hoặc Khác nhóm để chốt; Cần xem lại chỉ lưu nháp.')
        if finalize and (not reviewer.strip() or not notes.strip() or not source_checked):
            raise ValueError('Cần mã người duyệt, lý do và xác nhận đã đối chiếu cả hai bản gốc.')
        rows = copy.deepcopy(self.rows)
        row = rows[index]
        if finalize:
            for side in ['a', 'b']:
                self.source(row['document_id_' + side])
        # Lưu nháp giữ lựa chọn đang sửa nhưng không bị tính là đã chốt.
        row.update(decision=decision,
                   review_status={'same_group': 'accepted', 'different_group': 'different'}.get(decision, 'needs_review')
                   if finalize else 'needs_review', reviewer_id=reviewer.strip(), review_notes=notes.strip(),
                   source_checked='1' if source_checked else '0',
                   reviewed_at=datetime.now(timezone.utc).isoformat() if finalize else '')
        validate_decisions(rows)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '_' + uuid.uuid4().hex[:6]
        backup = self.batch / 'near_duplicate_backups' / (stamp + '.csv')
        backup.parent.mkdir(exist_ok=True)
        shutil.copy2(self.path, backup)
        if io.sha256(backup) != self.expected_hash:
            raise ValueError('Backup không khớp biểu đang sửa.')
        event = dict(utc=datetime.now(timezone.utc).isoformat(), pair_id=row['pair_id'],
                     reviewer_id=row['reviewer_id'], action='finalize_pair' if finalize else 'save_draft',
                     decision=row['decision'], source_checked=bool(source_checked),
                     before_sha256=self.expected_hash, backup=backup.name)
        audit = self.batch / 'near_duplicate_audit.jsonl'
        io.append_audit(audit, dict(event, phase='before_write'))
        io.write_csv_atomic(self.path, self.headers, rows)
        self.rows = rows
        self.expected_hash = io.sha256(self.path)
        io.append_audit(audit, dict(event, phase='committed', after_sha256=self.expected_hash))


class SourcePanel:
    """Bản xem trước cục bộ; không gọi AI hoặc gửi tài liệu ra ngoài."""
    def __init__(self, parent, session, side):
        import tkinter as tk
        from tkinter import ttk
        self.session = session
        self.side = side
        self.page = 0
        self.scale = 1.
        self.photo = None
        self.path = None
        self.error = ''
        self.resize_job = None
        self.frame = ttk.Frame(parent, padding=6)
        self.title = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.title, wraplength=600, font=('Segoe UI', 10, 'bold')).pack(fill='x')
        self.meta = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.meta, wraplength=600).pack(fill='x', pady=4)
        controls = ttk.Frame(self.frame)
        controls.pack(fill='x', pady=4)
        ttk.Button(controls, text='Mở bản gốc', command=self.open_original).pack(side='left')
        ttk.Button(controls, text='◀ Trang', command=lambda: self.move(-1)).pack(side='left', padx=4)
        ttk.Button(controls, text='Trang ▶', command=lambda: self.move(1)).pack(side='left')
        ttk.Button(controls, text='+', width=3, command=lambda: self.zoom(1.25)).pack(side='left', padx=4)
        ttk.Button(controls, text='−', width=3, command=lambda: self.zoom(.8)).pack(side='left')
        self.page_label = tk.StringVar()
        ttk.Label(controls, textvariable=self.page_label).pack(side='right')
        body = ttk.Frame(self.frame)
        body.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(body, background='#e7ebf0', highlightthickness=0)
        sy = ttk.Scrollbar(body, orient='vertical', command=self.canvas.yview)
        sx = ttk.Scrollbar(self.frame, orient='horizontal', command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        sy.pack(side='right', fill='y')
        sx.pack(fill='x')
        self.canvas.bind('<MouseWheel>', lambda e: self.canvas.yview_scroll(-int(e.delta / 120), 'units'))
        self.canvas.bind('<Configure>', self.schedule_resize)

    def schedule_resize(self, event):
        if self.resize_job is not None:
            self.canvas.after_cancel(self.resize_job)
        self.resize_job = self.canvas.after(150, self.resize)

    def resize(self):
        self.resize_job = None
        self.render()

    def show(self, document_id):
        self.document_id = document_id
        self.page = 0
        self.scale = 1.
        self.path = None
        doc = self.session.metadata.get(document_id, self.session.documents[document_id])
        role = 'GIỮ RIÊNG HOLDOUT' if document_id in self.session.reserved else self.session.partition.get(document_id, {}).get('preparation_role', 'Chưa có vai trò')
        role = {'legacy_train': 'Thuộc tập huấn luyện cũ', 'legacy_dev': 'Thuộc tập phát triển cũ',
                'legacy_test': 'Thuộc tập kiểm thử cũ đã dùng',
                'available_new_training_candidate': 'Ứng viên bổ sung huấn luyện',
                'unavailable_source': 'Nguồn chưa hợp lệ'}.get(role, role)
        if document_id in self.session.exposure_aliases:
            role = 'ĐÃ TỪNG ĐƯỢC AI XỬ LÝ — bản gốc khớp hash trong manifest'
        self.title.set(self.side + ': ' + Path(self.session.documents[document_id]['filename']).name)
        self.meta.set('Ngày: ' + (doc.get('doc_date') or 'Chưa chốt') + '  |  Family: ' +
                      (doc.get('family_id') or 'Chưa chốt') + '\n' + role)
        self.frame.update_idletasks()
        try:
            self.path = self.session.source(document_id)
        except ValueError as exc:
            self.error = str(exc)
            self.canvas.delete('all')
            self.canvas.create_text(24, 30, anchor='nw', width=480, fill='#9b2424',
                                    text='CHƯA THỂ CHỐT CẶP NÀY\n\n' + str(exc))
            self.page_label.set('Nguồn chưa hợp lệ')
            return
        self.render()

    def render(self):
        if self.path is None:
            return
        self.error = ''
        self.canvas.delete('all')
        self.canvas.yview_moveto(0)
        self.canvas.xview_moveto(0)
        try:
            if self.path.suffix.lower() != '.pdf':
                self.page_label.set('Dùng Mở bản gốc')
                self.canvas.create_text(24, 30, anchor='nw', width=500,
                                        text='Chọn Mở bản gốc để đối chiếu tài liệu này.')
                return
            import fitz
            from PIL import Image, ImageTk
            with fitz.open(self.path) as pdf:
                self.page = max(0, min(self.page, len(pdf) - 1))
                page = pdf[self.page]
                zoom = max(350, self.canvas.winfo_width() - 16) * self.scale / page.rect.width
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csRGB, alpha=False)
                self.photo = ImageTk.PhotoImage(Image.frombytes('RGB', [pix.width, pix.height], pix.samples))
                self.canvas.create_image(0, 0, image=self.photo, anchor='nw')
                self.canvas.configure(scrollregion=(0, 0, pix.width, pix.height))
                self.page_label.set(f'{self.page + 1}/{len(pdf)}')
        except Exception as exc:
            self.error = str(exc)
            self.canvas.create_text(24, 30, anchor='nw', width=500,
                                    text='Không xem trước được. Chọn Mở bản gốc.\n' + str(exc))

    def move(self, delta):
        self.page += delta
        self.render()

    def zoom(self, factor):
        self.scale = max(.5, min(2.5, self.scale * factor))
        self.render()

    def open_original(self):
        from tkinter import messagebox
        try:
            os.startfile(self.session.source(self.document_id))
        except (OSError, ValueError) as exc:
            messagebox.showerror('Không mở được', str(exc))


class PairTool:
    def __init__(self, root, session, reviewer=''):
        import tkinter as tk
        from tkinter import ttk, messagebox
        self.root, self.session = root, session
        self.messagebox = messagebox
        self.dirty = False
        self.loading = False
        self.index = next((i for i, r in enumerate(session.rows) if not is_reviewed(r)), 0)
        root.title('Chốt cặp gần trùng — SF2026')
        root.geometry(f'{min(1460, root.winfo_screenwidth() - 60)}x{min(960, root.winfo_screenheight() - 90)}')
        root.minsize(1040, 680)
        ttk.Style().configure('TLabel', font=('Segoe UI', 10))
        ttk.Style().configure('TButton', font=('Segoe UI', 10))
        self.status = tk.StringVar()
        ttk.Label(root, textvariable=self.status, padding=(12, 8), font=('Segoe UI', 13, 'bold')).pack(fill='x')
        ttk.Label(root, text='Cùng nhóm: trùng/bản sửa/chung nội dung cốt lõi cần giữ cùng tập.  '
                  'Khác nhóm: chỉ giống thể thức, nội dung độc lập.', padding=(12, 0)).pack(fill='x')
        body = ttk.Panedwindow(root, orient='horizontal')
        body.pack(fill='both', expand=True, padx=10, pady=6)
        queue = ttk.Frame(body, width=185)
        body.add(queue, weight=0)
        self.tree = ttk.Treeview(queue, columns=('state',), show='tree headings', selectmode='browse')
        self.tree.heading('#0', text='Cặp')
        self.tree.column('#0', width=60, stretch=False)
        self.tree.heading('state', text='Quyết định')
        self.tree.column('state', width=115)
        sy = ttk.Scrollbar(queue, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=sy.set)
        self.tree.pack(side='left', fill='both', expand=True)
        sy.pack(side='right', fill='y')
        for i, row in enumerate(session.rows):
            self.tree.insert('', 'end', iid=str(i), text=f'{i + 1:02}', values=(self.row_label(row),))
        self.tree.bind('<<TreeviewSelect>>', self.select)
        self.panels = [SourcePanel(body, session, side) for side in ['A', 'B']]
        for panel in self.panels:
            body.add(panel.frame, weight=1)
        form = ttk.Frame(root, padding=(12, 4))
        form.pack(fill='x')
        self.details = tk.StringVar()
        ttk.Label(form, textvariable=self.details).grid(row=0, column=0, columnspan=4, sticky='w', pady=3)
        ttk.Label(form, text='Mã người duyệt').grid(row=1, column=0, sticky='w')
        self.reviewer = tk.StringVar(value=reviewer)
        ttk.Entry(form, textvariable=self.reviewer, width=18).grid(row=1, column=1, sticky='w', padx=8)
        self.decision = tk.StringVar()
        choices = ttk.Frame(form)
        choices.grid(row=1, column=2, columnspan=2, sticky='w')
        for value, label in [('same_group', 'Cùng nhóm (F5)'), ('different_group', 'Khác nhóm (F6)'),
                             ('needs_source_check', 'Cần xem lại (F7)')]:
            ttk.Radiobutton(choices, text=label, value=value, variable=self.decision).pack(side='left', padx=8)
        ttk.Label(form, text='Lý do (chọn hoặc nhập)').grid(row=2, column=0, sticky='w', pady=7)
        self.notes = tk.StringVar()
        self.reason_entry = ttk.Combobox(form, textvariable=self.notes, values=REASONS, width=90)
        self.reason_entry.grid(row=2, column=1, columnspan=3, sticky='ew', padx=8)
        self.checked = tk.BooleanVar()
        ttk.Checkbutton(form, text='Đã đối chiếu cả hai bản gốc và xác nhận quyết định nhóm',
                        variable=self.checked).grid(row=3, column=1, columnspan=3, sticky='w', padx=8)
        form.columnconfigure(3, weight=1)
        buttons = ttk.Frame(root, padding=(12, 8))
        buttons.pack(fill='x')
        ttk.Button(buttons, text='Trước (PgUp)', command=lambda: self.navigate(-1)).pack(side='left')
        ttk.Button(buttons, text='Tiếp (PgDn)', command=lambda: self.navigate(1)).pack(side='left', padx=6)
        ttk.Button(buttons, text='Tới cặp chưa chốt', command=self.next_pending).pack(side='left')
        ttk.Button(buttons, text='Chốt và tiếp (Ctrl+Enter)', command=self.finalize).pack(side='right')
        ttk.Button(buttons, text='Lưu nháp (Ctrl+S)', command=lambda: self.save(False)).pack(side='right', padx=8)
        ttk.Label(root, text='Lưu quyết định tại near_duplicate_decisions.csv; '
                  'chưa đổi family/metadata, gold, split hoặc reservation.', padding=(12, 0, 12, 8)).pack(fill='x')
        for var in [self.reviewer, self.decision, self.notes, self.checked]:
            var.trace_add('write', self.mark_dirty)
        for key, value in [('F5', 'same_group'), ('F6', 'different_group'), ('F7', 'needs_source_check')]:
            root.bind('<' + key + '>', lambda e, v=value: self.decision.set(v))
        root.bind('<Control-Return>', lambda e: self.finalize())
        root.bind('<Control-s>', lambda e: self.save(False))
        root.bind('<Prior>', lambda e: self.navigate(-1))
        root.bind('<Next>', lambda e: self.navigate(1))
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.show()

    def mark_dirty(self, *args):
        if not self.loading:
            self.dirty = True

    @staticmethod
    def row_label(row):
        label = DECISIONS[row['decision']]
        return label if is_reviewed(row) or row['decision'] not in FINAL else 'Nháp: ' + label

    def show(self):
        self.loading = True
        row = self.session.rows[self.index]
        p = self.session.progress()
        self.status.set(f'Cặp {self.index + 1}/{p["total"]}  |  Đã chốt {p["reviewed"]}/{p["total"]}'
                        f'  |  Còn {p["pending"]}  |  Family cần đối soát: {p["family_decisions_to_reconcile"]}')
        self.decision.set(row['decision'])
        self.notes.set(row['review_notes'])
        if row['reviewer_id']:
            self.reviewer.set(row['reviewer_id'])
        self.checked.set(False)
        reason = {'number_normalized_text_match': 'Text khớp sau chuẩn hóa số',
                  'word5_shingle_similarity_candidate': 'Ứng viên giống cụm từ'}.get(row['reason'], row['reason'])
        self.details.set(f'{reason}  |  Jaccard: {float(row["jaccard"]):.3f}  |  '
                         f'Containment: {float(row["containment"]):.3f}  — điểm máy chỉ để tham khảo')
        self.tree.selection_set(str(self.index))
        self.tree.see(str(self.index))
        for panel, side in zip(self.panels, ['a', 'b']):
            panel.show(row['document_id_' + side])
        self.loading = False
        self.dirty = False

    def save(self, finalize=False):
        try:
            self.session.save(self.index, self.decision.get(), self.reviewer.get(), self.notes.get(),
                              self.checked.get(), finalize)
            self.dirty = False
            row = self.session.rows[self.index]
            self.tree.item(str(self.index), values=(self.row_label(row),))
            p = self.session.progress()
            self.status.set(f'Cặp {self.index + 1}/{p["total"]}  |  Đã chốt {p["reviewed"]}/{p["total"]}'
                            f'  |  Còn {p["pending"]}  |  Family cần đối soát: {p["family_decisions_to_reconcile"]}')
            return True
        except (OSError, ValueError) as exc:
            self.messagebox.showerror('Chưa lưu được', str(exc))
            return False

    def finalize(self):
        if self.save(True):
            if self.session.progress()['all_pairs_reviewed']:
                self.messagebox.showinfo('Đã chốt toàn bộ cặp', 'Đã lưu quyết định của bạn. '
                                         'Bước tiếp theo là đối soát family và khóa holdout; chưa tự áp dụng.')
            else:
                self.next_pending(skip_prompt=True)

    def before_move(self):
        if not self.dirty:
            return True
        answer = self.messagebox.askyesnocancel('Chưa lưu', 'Lưu nháp trước khi chuyển cặp hoặc đóng?')
        return self.save(False) if answer else answer is False

    def navigate(self, delta):
        target = self.index + delta
        if 0 <= target < len(self.session.rows) and self.before_move():
            self.index = target
            self.show()

    def select(self, event):
        selected = self.tree.selection()
        if self.loading or not selected or int(selected[0]) == self.index:
            return
        target = int(selected[0])
        if self.before_move():
            self.index = target
            self.show()
        else:
            self.loading = True
            self.tree.selection_set(str(self.index))
            self.loading = False

    def next_pending(self, skip_prompt=False):
        if not skip_prompt and not self.before_move():
            return
        for delta in range(1, len(self.session.rows) + 1):
            target = (self.index + delta) % len(self.session.rows)
            if not is_reviewed(self.session.rows[target]):
                self.index = target
                self.show()
                return

    def close(self):
        if self.before_move():
            self.root.destroy()


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, default=DEFAULT_BATCH)
    parser.add_argument('--reviewer-id', default='')
    parser.add_argument('--check', action='store_true', help='Kiểm tra nguồn và tiến độ, không ghi file.')
    parser.add_argument('--force-unlock', action='store_true', help='Chỉ dùng khi chắc chắn tool cũ đã đóng.')
    args = parser.parse_args()
    session = PairSession(args.batch)
    if args.check:
        print(json.dumps(session.progress(), ensure_ascii=True, indent=2))
        return
    session.open(args.force_unlock)
    try:
        import tkinter as tk
        root = tk.Tk()
        PairTool(root, session, args.reviewer_id)
        root.mainloop()
    finally:
        session.close()


if __name__ == '__main__':
    main()
