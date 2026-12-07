"""Review nhãn DEV có truy vết; ghi quyết định riêng, không sửa gold/split."""
import argparse
import json
import os
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import adjudicate_pilot as io

ROOT = Path(__file__).resolve().parents[1]
KEY = 'annotation_unit_id'
IDENTITY = [KEY, 'document_id', 'source_locations', 'member_segment_ids', 'unit_text']
VALID = {('0', '0'), ('1', '0'), ('1', '1')}
COLUMNS = [KEY, 'document_id', 'old_task_present', 'old_commune_relevance',
           'decision', 'new_task_present', 'new_commune_relevance',
           'reviewer_id', 'rationale', 'updated_utc', 'research_status']
SOURCES = {
    'gold': 'data/annotations/gold_batch_01_units_approved.csv',
    'flags': 'results/quality/batch01_dev_error_review.csv',
    'context': 'data/annotations/annotation_unit_proposals.csv',
    'split': 'data/splits/batch_01_unit_split.csv',
    'documents': 'data/processed/documents_manifest.csv',
}
OUTPUT = ROOT/'data/annotations/batch01_dev_label_review.csv'


def read(path):
    return io.read_csv_rows(path)[1]


def build_queue(gold, flags, context, splits):
    for name, rows, key in [('gold', gold, KEY), ('flags', flags, KEY),
                            ('context', context, KEY), ('split', splits, 'document_id')]:
        io.validate_unique(rows, key, name)
    by_gold = {r[KEY]: r for r in gold}
    by_context = {r[KEY]: r for r in context}
    by_split = {r['document_id']: r['split'] for r in splits}
    selected = [r for r in flags if r['gold_review_required'] == 'yes']
    if not selected:
        raise ValueError('Không có unit cần rà.')
    queue = []
    for flag in selected:
        source = by_gold.get(flag[KEY])
        ctx = by_context.get(flag[KEY])
        if not source or not ctx or any(source[k] != ctx[k] for k in IDENTITY):
            raise ValueError(f'Gold/context không khớp: {flag[KEY]}')
        if by_split.get(source['document_id']) != 'dev':
            raise ValueError('Chỉ được review các unit thuộc DEV.')
        if source['label_status'] != 'approved' or (source['task_present'], source['commune_relevance']) not in VALID:
            raise ValueError('Gold nguồn chưa hợp lệ.')
        row = dict.fromkeys(COLUMNS, '')
        row.update(annotation_unit_id=source[KEY], document_id=source['document_id'],
                   old_task_present=source['task_present'], old_commune_relevance=source['commune_relevance'],
                   research_status='DEV_LABEL_REVIEW_DRAFT_NOT_GOLD')
        queue.append(row)
    return queue


def decide(row, action, pair, reviewer, rationale):
    """Kiểm tra trước khi cập nhật, không biến needs_merge thành nhãn giả."""
    if action not in {'keep', 'change', 'needs_merge', 'needs_source_check'}:
        raise ValueError('Quyết định không hợp lệ.')
    if not reviewer.strip() or not rationale.strip():
        raise ValueError('Cần mã người duyệt và lý do trước khi lưu.')
    old = (row['old_task_present'], row['old_commune_relevance'])
    if action == 'keep':
        pair = old
    elif action == 'change':
        if pair not in VALID or pair == old:
            raise ValueError('Đổi nhãn cần tổ hợp hợp lệ khác nhãn cũ; chọn Giữ nhãn nếu không đổi.')
    else:
        pair = ('', '')
    row.update(decision=action, new_task_present=pair[0], new_commune_relevance=pair[1],
               reviewer_id=reviewer.strip(), rationale=rationale.strip(),
               updated_utc=datetime.now(timezone.utc).isoformat())


def validate_saved(rows, expected):
    io.validate_unique(rows, KEY, 'review')
    by_id = {r[KEY]: r for r in expected}
    if set(by_id) != {r[KEY] for r in rows}:
        raise ValueError('Review không khớp tập unit cần rà.')
    for r in rows:
        base = by_id[r[KEY]]
        for field in ('document_id', 'old_task_present', 'old_commune_relevance', 'research_status'):
            if r[field] != base[field]:
                raise ValueError('Identity/nhãn gốc trong review đã thay đổi.')
        if r['decision']:
            check = dict(r)
            decide(check, r['decision'], (r['new_task_present'], r['new_commune_relevance']),
                   r['reviewer_id'], r['rationale'])
            if not r['updated_utc'] or any(check[f] != r[f] for f in ('new_task_present', 'new_commune_relevance')):
                raise ValueError('Quyết định lưu không hợp lệ.')


def load(output=OUTPUT):
    data = {k: read(ROOT/p) for k, p in SOURCES.items()}
    expected = build_queue(data['gold'], data['flags'], data['context'], data['split'])
    hashes = {k: io.sha256(ROOT/p) for k, p in SOURCES.items()}
    manifest = output.with_suffix('.manifest.json')
    if output.exists():
        locked = json.loads(manifest.read_text(encoding='utf-8'))
        if locked['source_hashes'] != hashes:
            raise ValueError('Nguồn review đã thay đổi so với manifest khóa.')
        headers, rows = io.read_csv_rows(output)
        io.require_columns(headers, COLUMNS, 'review')
        validate_saved(rows, expected)
    else:
        if manifest.exists():
            raise ValueError('Có manifest nhưng thiếu CSV review; cần kiểm tra phục hồi.')
        rows = expected
    return data, rows, hashes


def ensure_output(output, rows, hashes):
    if not output.exists():
        io.write_json_atomic(output.with_suffix('.manifest.json'), {
            'source_paths': SOURCES, 'source_hashes': hashes, 'queue_size': len(rows),
            'created_utc': datetime.now(timezone.utc).isoformat(),
            'research_status': 'DEV_LABEL_REVIEW_DRAFT_NOT_GOLD',
        })
        io.write_csv_atomic(output, COLUMNS, rows)


class ReviewApp:
    def __init__(self, root, data, rows, output, reviewer):
        import tkinter as tk
        from tkinter import ttk, messagebox
        from tkinter.scrolledtext import ScrolledText
        self.tk, self.messagebox = tk, messagebox
        self.root, self.rows, self.output = root, rows, output
        self.data = data
        self.index = next((i for i, r in enumerate(rows) if not r['decision']), 0)
        self.dirty = False
        self.reviewer = tk.StringVar(value=reviewer)
        self.status = tk.StringVar()
        self.by_gold = {r[KEY]: r for r in data['gold']}
        self.flags = {r[KEY]: r for r in data['flags']}
        self.by_doc = {}
        for r in data['context']:
            self.by_doc.setdefault(r['document_id'], []).append(r)
        root.title('Rà nhãn DEV batch 01 — quyết định lưu riêng')
        root.geometry('1180x900')
        root.minsize(850, 650)
        tk.Label(root, textvariable=self.status, anchor='w').pack(fill='x', padx=10, pady=5)
        identity = tk.Frame(root)
        identity.pack(fill='x', padx=10)
        tk.Label(identity, text='Mã người duyệt:').pack(side='left')
        tk.Entry(identity, textvariable=self.reviewer, width=20).pack(side='left')
        tk.Button(identity, text='Mở file nguồn', command=self.open_source).pack(side='right')
        self.issue = tk.Label(root, anchor='w', justify='left', wraplength=1080)
        self.issue.pack(fill='x', padx=10, pady=6)
        tabs = ttk.Notebook(root)
        tabs.pack(fill='both', expand=True, padx=10)
        self.views = []
        for title in ['Unit và ngữ cảnh ±3', 'Toàn văn đã trích xuất']:
            view = ScrolledText(tabs, wrap='word', font=('Segoe UI', 11))
            view.tag_configure('current', background='#fff2b3')
            tabs.add(view, text=title)
            self.views.append(view)
        tk.Label(root, text='Lý do quyết định (bắt buộc):', anchor='w').pack(fill='x', padx=10)
        self.reason = ScrolledText(root, height=4, wrap='word')
        self.reason.pack(fill='x', padx=10)
        self.reason.bind('<<Modified>>', self.on_modified)
        buttons = tk.Frame(root)
        buttons.pack(fill='x', padx=10, pady=5)
        for label, action, pair in [
            ('Giữ nhãn', 'keep', ('', '')), ('F5: 0/0', 'change', ('0', '0')),
            ('F6: 1/0', 'change', ('1', '0')), ('F7: 1/1', 'change', ('1', '1')),
            ('Cần ghép', 'needs_merge', ('', '')), ('Kiểm tra nguồn', 'needs_source_check', ('', '')),
        ]:
            tk.Button(buttons, text=label, command=lambda a=action, p=pair: self.save(a, p)).pack(side='left', padx=2)
        nav = tk.Frame(root)
        nav.pack(fill='x', padx=10, pady=5)
        tk.Button(nav, text='Trước', command=lambda: self.move(-1)).pack(side='left')
        tk.Button(nav, text='Để sau / Tiếp', command=lambda: self.move(1)).pack(side='left', padx=5)
        tk.Button(nav, text='Tới unit chưa rà', command=self.next_pending).pack(side='left')
        for key, pair in [('F5', ('0', '0')), ('F6', ('1', '0')), ('F7', ('1', '1'))]:
            root.bind(f'<{key}>', lambda event, p=pair: self.save('change', p))
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.show()

    def on_modified(self, event):
        if self.reason.edit_modified():
            self.dirty = True
            self.reason.edit_modified(False)

    def show(self):
        r = self.rows[self.index]
        g = self.by_gold[r[KEY]]
        self.status.set(f'{self.index+1}/{len(self.rows)} | {r[KEY]} | '
                        f'Gold cũ {r["old_task_present"]}/{r["old_commune_relevance"]} | '
                        f'Đã lưu: {r["decision"] or "chưa rà"} '
                        f'{r["new_task_present"]}/{r["new_commune_relevance"]}')
        self.issue.configure(text=f'Lý do cần rà: {self.flags[r[KEY]]["review_reason"]}\n'
                             f'Vị trí: {g["source_locations"]} | {r["document_id"]}')
        doc = self.by_doc[r['document_id']]
        position = next(i for i, v in enumerate(doc) if v[KEY] == r[KEY])
        for view, units in zip(self.views, [doc[max(0, position-3):position+4], doc]):
            view.configure(state='normal')
            view.delete('1.0', 'end')
            for v in units:
                current = v[KEY] == r[KEY]
                start = view.index('end-1c')
                if current:
                    view.mark_set('target_unit', start)
                view.insert('end', f'{">>> UNIT ĐANG RÀ" if current else "Ngữ cảnh"} | '
                            f'{v["source_locations"]}\n{v["unit_text"]}\n\n', 'current' if current else '')
            view.configure(state='disabled')
            view.see('target_unit')
        self.reason.delete('1.0', 'end')
        self.reason.insert('1.0', r['rationale'])
        self.reason.edit_modified(False)
        self.dirty = False

    def confirm_leave(self):
        return not self.dirty or self.messagebox.askyesno('Ghi chú chưa lưu',
            'Lý do đang nhập chưa được lưu thành quyết định. Bỏ phần đang nhập để tiếp tục?')

    def move(self, delta):
        if self.confirm_leave():
            self.index = max(0, min(len(self.rows)-1, self.index+delta))
            self.show()

    def next_pending(self):
        if not self.confirm_leave():
            return
        for offset in range(1, len(self.rows)+1):
            i = (self.index+offset) % len(self.rows)
            if not self.rows[i]['decision']:
                self.index = i
                self.show()
                return
        self.messagebox.showinfo('Đã rà', 'Mọi unit đã có quyết định; các mục cần ghép/kiểm tra nguồn vẫn cần xử lý riêng.')

    def save(self, action, pair):
        try:
            # Kiểm tra nguồn một lần nữa trước khi ghi quyết định.
            load(self.output)
            old = self.rows[self.index]
            updated = dict(old)
            if action == 'change' and pair == (old['old_task_present'], old['old_commune_relevance']):
                action = 'keep'
            decide(updated, action, pair, self.reviewer.get(), self.reason.get('1.0', 'end-1c'))
            candidate = [updated if i == self.index else r for i, r in enumerate(self.rows)]
            io.write_csv_atomic(self.output, COLUMNS, candidate)
            self.rows[self.index] = updated
            io.append_audit_event(self.output.with_suffix('.audit.jsonl'), {
                'event_type': 'dev_label_review.saved', KEY: updated[KEY],
                'reviewer_id': updated['reviewer_id'], 'utc': updated['updated_utc'],
                'before_decision': old['decision'], 'after_decision': action,
                'new_task_present': updated['new_task_present'],
                'new_commune_relevance': updated['new_commune_relevance'],
                'rationale_present': True, 'output_sha256': io.sha256(self.output),
            })
            self.dirty = False
            self.next_pending()
        except (ValueError, OSError) as exc:
            self.messagebox.showerror('Không thể lưu', str(exc))

    def open_source(self):
        try:
            doc = next(r for r in self.data['documents'] if r['document_id'] == self.rows[self.index]['document_id'])
            path = (ROOT/doc['filename']).resolve()
            if not path.is_relative_to(ROOT) or not path.is_file() or path.suffix.lower() not in {'.pdf', '.doc', '.docx'}:
                raise ValueError('Không tìm thấy file nguồn hợp lệ.')
            if io.sha256(path) != doc['file_sha256']:
                raise ValueError('Hash file nguồn không khớp manifest.')
            os.startfile(path)
        except (ValueError, OSError, StopIteration) as exc:
            self.messagebox.showerror('Không thể mở nguồn', str(exc))

    def close(self):
        if self.confirm_leave():
            self.root.destroy()


def main():
    import sys
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--reviewer-id', default='')
    args = parser.parse_args()
    if args.check:
        _, rows, _ = load()
        print(f'Unit={len(rows)}; quyết định={dict(Counter(r["decision"] or "pending" for r in rows))}; '
              f'file_exists={OUTPUT.exists()}')
        return
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    lock = io.acquire_lock(OUTPUT)
    try:
        data, rows, hashes = load()
        ensure_output(OUTPUT, rows, hashes)
        if args.prepare:
            print(f'Đã chuẩn bị {len(rows)} unit: {OUTPUT}')
            return
        if not args.reviewer_id.strip():
            raise ValueError('Hãy cung cấp --reviewer-id là mã người thực sự rà nhãn.')
        backup = ROOT/'evidence/dev_label_review_backups'/datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
        backup.mkdir(parents=True)
        shutil.copy2(OUTPUT, backup/OUTPUT.name)
        if io.sha256(OUTPUT) != io.sha256(backup/OUTPUT.name):
            raise ValueError('Hash backup không khớp.')
        import tkinter as tk
        root = tk.Tk()
        ReviewApp(root, data, rows, OUTPUT, args.reviewer_id)
        root.mainloop()
    finally:
        io.release_lock(lock)


if __name__ == '__main__':
    main()
