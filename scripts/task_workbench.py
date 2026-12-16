"""Workbench local: đề xuất nhiệm vụ -> review -> gợi ý phòng -> xác nhận."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import task_workbench_core as core


class WorkbenchApp:
    def __init__(self, root, session, reviewer):
        import tkinter as tk
        from tkinter import ttk, messagebox, simpledialog
        from tkinter.scrolledtext import ScrolledText
        self.tk, self.messagebox, self.simpledialog = tk, messagebox, simpledialog
        self.root, self.session = root, session
        self.lock = core.io.acquire_lock(session.state_path)
        self.dirty = False
        self.displayed_id = None
        self.loading = False
        self.reviewer = tk.StringVar(value=reviewer)
        self.when = tk.StringVar(value='')
        self.unit = tk.StringVar(value='')
        self.status = tk.StringVar()
        root.title('Nhiệm vụ và phân luồng — local review')
        root.geometry('1380x940')
        root.minsize(1050, 750)
        root.protocol('WM_DELETE_WINDOW', self.close)
        tk.Label(root, textvariable=self.status, anchor='w', wraplength=1250).pack(fill='x', padx=8, pady=4)
        draft = not session.config.get('confirmed') or not session.config.get('catalog_complete')
        tk.Label(root, text=(f'PHÂN LUỒNG THAM KHẢO: đã nạp {len(session.config["units"])} đơn vị; '
                            'cấu hình chưa được xác nhận đầy đủ về căn cứ/hiệu lực, phòng chọn chỉ lưu tạm.' if draft else
                            'Cấu hình phòng đã xác nhận. Mọi nhiệm vụ cần review trước phân luồng.'),
                 fg='#9c4a00', wraplength=1250, anchor='w').pack(fill='x', padx=8)
        header = tk.Frame(root)
        header.pack(fill='x', padx=8)
        tk.Label(header, text='Người review:').pack(side='left')
        tk.Entry(header, textvariable=self.reviewer, width=15).pack(side='left')
        tk.Button(header, text='Mở nguồn PDF/DOCX', command=self.open_source).pack(side='right')
        tk.Button(header, text='Xuất JSON phiên hiện tại', command=self.export).pack(side='right')
        panes = ttk.Panedwindow(root, orient='horizontal')
        panes.pack(fill='both', expand=True, padx=8, pady=5)
        left, right = tk.Frame(panes), tk.Frame(panes)
        panes.add(left, weight=1)
        panes.add(right, weight=2)
        tk.Label(left, text='Đoạn nguồn — chọn đoạn để bổ sung nhiệm vụ').pack(anchor='w')
        self.sources = tk.Listbox(left, height=7, exportselection=False)
        self.sources.pack(fill='x')
        for s in session.segments:
            self.sources.insert('end', f'{s["source_location"]} | {s["segment_id"]}')
        self.sources.bind('<<ListboxSelect>>', self.show_source)
        self.source_text = ScrolledText(left, wrap='word', height=20, font=('Segoe UI', 10))
        self.source_text.pack(fill='both', expand=True)
        tk.Label(left, text='Nhiệm vụ hoạt động — Ctrl+click để chọn nhiều mục gộp').pack(anchor='w')
        self.tasks = tk.Listbox(left, height=9, selectmode='extended', exportselection=False)
        self.tasks.pack(fill='x')
        self.tasks.bind('<<ListboxSelect>>', self.select_task)
        self.identity = tk.Label(right, anchor='w', wraplength=800)
        self.identity.pack(fill='x')
        tk.Label(right, text='Nội dung nhiệm vụ (khi tách: mỗi dòng là một nhiệm vụ)').pack(anchor='w')
        self.text = ScrolledText(right, height=7, wrap='word', font=('Segoe UI', 11))
        self.text.pack(fill='both', expand=True)
        self.text.bind('<<Modified>>', self.modified)
        self.values = {}
        for field, label in [('source_actor', 'Chủ thể được nêu (chưa phải phòng xử lý)'),
                             ('actor_role', 'Vai trò chủ trì/phối hợp (nếu có căn cứ)'),
                             ('deadline_raw', 'Thời hạn nguyên văn'), ('deadline_iso', 'Ngày chuẩn YYYY-MM-DD (nếu đủ căn cứ)'),
                             ('deliverable', 'Sản phẩm được yêu cầu — kiểm tra gợi ý'),
                             ('members', 'Segment nguồn, cách nhau bằng dấu ;')]:
            tk.Label(right, text=label).pack(anchor='w')
            var = tk.StringVar()
            var.trace_add('write', self.mark_dirty)
            tk.Entry(right, textvariable=var).pack(fill='x')
            self.values[field] = var
        tk.Label(right, text='Lý do thao tác (bắt buộc cho lưu/tách/gộp/xóa/phân luồng)').pack(anchor='w')
        self.reason = tk.Entry(right)
        self.reason.pack(fill='x')
        actions = tk.Frame(right)
        actions.pack(fill='x', pady=4)
        for title, fn in [('Lưu sửa', lambda: self.edit(False)), ('Xác nhận trường', lambda: self.edit(True)),
                          ('Thêm từ nguồn', self.add), ('Tách', self.split), ('Gộp các mục chọn', self.merge),
                          ('Loại đề xuất', self.delete)]:
            tk.Button(actions, text=title, command=fn).pack(side='left', padx=2)
        route_box = tk.LabelFrame(right, text='Phân luồng riêng cho nhiệm vụ đang chọn')
        route_box.pack(fill='both', expand=True)
        tk.Label(route_box, text='Thời điểm áp dụng (YYYY-MM-DD; để trống sẽ chỉ xem thử):').pack(anchor='w')
        tk.Entry(route_box, textvariable=self.when).pack(fill='x')
        tk.Button(route_box, text='Tạo gợi ý phòng', command=self.suggest).pack(anchor='w')
        self.routing = ScrolledText(route_box, height=8, wrap='word')
        self.routing.pack(fill='both', expand=True)
        choices = ['']+[u['unit_id'] for u in session.config['units']]
        ttk.Combobox(route_box, values=choices, textvariable=self.unit, state='readonly').pack(fill='x')
        tk.Button(route_box, text='Ghi nhận phòng chọn / để trống để từ chối', command=self.route_decision).pack(anchor='w')
        self.refresh()

    def mark_dirty(self, *args):
        if not self.loading:
            self.dirty = True

    def modified(self, event):
        if self.text.edit_modified():
            self.mark_dirty()
            self.text.edit_modified(False)

    def selected_ids(self):
        return [self.active[i]['task_id'] for i in self.tasks.curselection()]

    def one(self):
        ids = self.selected_ids()
        if len(ids) != 1:
            raise ValueError('Chọn đúng một nhiệm vụ cho thao tác này.')
        if ids[0] != self.displayed_id:
            raise ValueError('Nhiệm vụ hiển thị chưa khớp lựa chọn; hãy chọn lại mục cần sửa.')
        return ids[0]

    def who_why(self):
        return self.reviewer.get().strip(), self.reason.get().strip()

    def source_ids(self):
        return [s.strip() for s in self.values['members'].get().split(';') if s.strip()]

    def refresh(self, select_id=None):
        self.loading = True
        self.active = self.session.active()
        self.tasks.delete(0, 'end')
        for t in self.active:
            self.tasks.insert('end', f'{t["extraction_status"]} | {t["fields"]["task_text"][:100]}')
        self.status.set(f'Phiên {self.session.path.name} | {len(self.active)} nhiệm vụ hoạt động | '
                        f'lần lưu {self.session.state["revision"]} | {self.session.state["document_id"]}')
        self.dirty = False
        self.loading = False
        if self.active:
            position = next((i for i, t in enumerate(self.active) if t['task_id'] == select_id), 0)
            self.tasks.selection_set(position)
            self.populate(self.active[position])
        else:
            self.displayed_id = None
            self.loading = True
            self.text.delete('1.0', 'end')
            for v in self.values.values():
                v.set('')
            self.text.edit_modified(False)
            self.loading = False
            self.dirty = False

    def confirm_discard(self):
        return not self.dirty or self.messagebox.askyesno('Trường chưa lưu', 'Bỏ các trường chưa lưu để chuyển nhiệm vụ?')

    def select_task(self, event=None):
        ids = self.selected_ids()
        if len(ids) == 1:
            if self.confirm_discard():
                self.populate(self.session.get(ids[0]))
            elif self.displayed_id:
                self.tasks.selection_clear(0, 'end')
                for i, t in enumerate(self.active):
                    if t['task_id'] == self.displayed_id:
                        self.tasks.selection_set(i)

    def populate(self, t):
        self.loading = True
        self.displayed_id = t['task_id']
        self.identity.configure(text=f'{t["task_id"]} | nguồn: {";".join(t["member_segment_ids"])}\n'
                                'Đề xuất có thể bỏ sót hoặc nhầm; rà toàn văn và bổ sung nếu cần.')
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', t['fields']['task_text'])
        for f in core.FIELDS[1:]:
            self.values[f].set(t['fields'][f])
        self.values['members'].set(';'.join(t['member_segment_ids']))
        self.text.edit_modified(False)
        self.when.set((t.get('routing_suggestion') or {}).get('routing_as_of', ''))
        self.unit.set('')
        self.routing.configure(state='normal')
        self.routing.delete('1.0', 'end')
        suggestion = t.get('routing_suggestion')
        if suggestion:
            self.routing.insert('end', f'Trạng thái: {suggestion["reason"]}; abstain={suggestion["abstain"]}\n')
            for candidate in suggestion['candidates']:
                self.routing.insert('end', f'{candidate["unit_id"]} — {candidate["unit_name"]}\n'
                                    f'Từ khóa: {", ".join(candidate["matched_keywords"])}\n'
                                    f'Căn cứ: {candidate["authority_source"]}\n\n')
                for group in candidate.get('matched_function_groups', []):
                    pages = ', '.join(str(p) for p in group.get('source_pages', []))
                    self.routing.insert('end', f'Nhóm chức năng: {group["title"]}; '
                                        f'{group["source_reference"]}' + (f'; trang {pages}' if pages else '') + '\n')
            for excluded in suggestion.get('excluded_candidates', []):
                self.routing.insert('end', f'Ngoài phạm vi tài liệu của {excluded["unit_id"]}: '
                                    f'{", ".join(excluded["matched_exclusions"])}\n'
                                    f'Căn cứ: {excluded["source_basis"]}\n\n')
            for review in suggestion.get('review_triggers', []):
                self.routing.insert('end', 'Cần rà chủ trì/phối hợp: ' + review['review_note'] + '\n'
                                    + 'Căn cứ: ' + review['source_basis'] + '\n\n')
        else:
            self.routing.insert('end', 'Chưa có gợi ý phòng. Xác nhận trường trước khi phân luồng.')
        if t.get('routing_decision'):
            self.routing.insert('end', '\nQuyết định đã lưu: '+json.dumps(t['routing_decision'], ensure_ascii=False))
        self.routing.configure(state='disabled')
        for i, s in enumerate(self.session.segments):
            if s['segment_id'] in t['member_segment_ids']:
                self.sources.selection_clear(0, 'end')
                self.sources.selection_set(i)
                self.sources.see(i)
                self.show_source()
                break
        self.loading = False
        self.dirty = False

    def show_source(self, event=None):
        selected = self.sources.curselection()
        if not selected:
            return
        i = selected[0]
        s = self.session.segments[i]
        self.source_text.configure(state='normal')
        self.source_text.delete('1.0', 'end')
        self.source_text.insert('end', f'>>> ĐOẠN ĐANG CHỌN | {s["segment_id"]}\n{s["segment_text"]}\n\n')
        for r in self.session.segments[max(0, i-3):i+4]:
            if r is not s:
                self.source_text.insert('end', f'{r["source_location"]} | {r["segment_id"]}\n{r["segment_text"]}\n\n')
        self.source_text.configure(state='disabled')

    def perform(self, fn, selected_id=None):
        try:
            result = fn()
            self.refresh(result[0] if isinstance(result, list) and result else selected_id)
        except (ValueError, OSError, StopIteration) as exc:
            self.messagebox.showerror('Không thực hiện được', str(exc))

    def edit(self, confirm):
        def op():
            fields = {f: self.values[f].get() for f in core.FIELDS[1:]}
            fields['task_text'] = self.text.get('1.0', 'end-1c')
            self.session.edit(self.one(), fields, self.source_ids(), *self.who_why(), confirm=confirm)
        self.perform(op, self.selected_ids()[0] if len(self.selected_ids()) == 1 else None)

    def add(self):
        def op():
            selected = self.sources.curselection()
            if not selected:
                raise ValueError('Chọn đoạn nguồn ở cột trái để thêm nhiệm vụ.')
            s = self.session.segments[selected[0]]
            text = self.simpledialog.askstring('Thêm nhiệm vụ bị bỏ sót', 'Nội dung nhiệm vụ:', initialvalue=s['segment_text'], parent=self.root)
            if text is None:
                return
            return self.session.add([text], [s['segment_id']], *self.who_why())
        self.perform(op)

    def split(self):
        self.perform(lambda: self.session.split(self.one(),
            [s.strip() for s in self.text.get('1.0', 'end-1c').splitlines() if s.strip()], *self.who_why()))

    def merge(self):
        def op():
            ids = self.selected_ids()
            if len(ids) < 2:
                raise ValueError('Ctrl+click chọn ít nhất hai nhiệm vụ.')
            combined = '\n'.join(self.session.get(k)['fields']['task_text'] for k in ids)
            text = self.simpledialog.askstring('Gộp nhiệm vụ', 'Xác nhận nội dung nhiệm vụ ghép:',
                                              initialvalue=combined, parent=self.root)
            if text is not None:
                return self.session.merge(ids, text, *self.who_why())
        self.perform(op)

    def delete(self):
        self.perform(lambda: self.session.delete(self.selected_ids(), *self.who_why()))

    def require_saved(self):
        if self.dirty:
            raise ValueError('Các trường đang sửa chưa lưu; xác nhận trường trước khi phân luồng.')

    def suggest(self):
        def op():
            self.require_saved()
            self.session.suggest_route(self.one(), self.when.get().strip(), *self.who_why())
        self.perform(op, self.selected_ids()[0] if len(self.selected_ids()) == 1 else None)

    def route_decision(self):
        def op():
            self.require_saved()
            task = self.session.get(self.one())
            if (task.get('routing_suggestion') or {}).get('routing_as_of', '') != self.when.get().strip():
                raise ValueError('Thời điểm đã thay đổi; hãy tạo lại gợi ý phòng.')
            self.session.decide_route(self.one(), self.unit.get(), *self.who_why())
        self.perform(op, self.selected_ids()[0] if len(self.selected_ids()) == 1 else None)

    def open_source(self):
        meta = json.loads((self.session.path/'session_manifest.json').read_text(encoding='utf-8'))
        self.perform(lambda: os.startfile(self.session.path/meta['source_snapshot']))

    def export(self):
        def op():
            self.require_saved()
            self.session.verify()
            path = self.session.path/f'export_{datetime.now(timezone.utc):%Y%m%d_%H%M%S_%f}.json'
            core.io.write_json_atomic(path, dict(research_status='WORKBENCH_EXPORT_NOT_GOLD',
                document_id=self.session.state['document_id'], revision=self.session.state['revision'],
                review_sha256=core.io.sha256(self.session.state_path),
                tasks=self.session.active(), includes_unreviewed=True,
                note='Phải kiểm tra extraction_status và routing_decision; không dùng như kết quả nghiên cứu.'))
            self.messagebox.showinfo('Đã xuất', str(path))
        self.perform(op, self.selected_ids()[0] if len(self.selected_ids()) == 1 else None)

    def close(self):
        if self.confirm_discard():
            core.io.release_lock(self.lock)
            self.root.destroy()


def launcher(reviewer):
    import tkinter as tk
    from tkinter import ttk, messagebox
    root = tk.Tk()
    root.title('Mở workbench nhiệm vụ')
    root.geometry('1000x330')
    docs = core.allowed_documents()
    labels = [f'{d["document_id"]} | {Path(d["filename"]).name}' for d in docs]
    tk.Label(root, text='Văn bản train/dev (TEST được giữ riêng):').pack(anchor='w', padx=10)
    pick = ttk.Combobox(root, values=labels, state='readonly', width=140)
    pick.pack(fill='x', padx=10, pady=8)
    if labels:
        pick.current(0)
    preview = tk.BooleanVar(value=True)
    tk.Checkbutton(root, text='Xem thử phân luồng từ tài liệu phòng DỰ THẢO (chưa đầy đủ/hiệu lực)', variable=preview).pack(anchor='w')
    sessions = sorted((core.ROOT/'data/annotations/task_workbench').glob('*/review.json'), reverse=True)
    tk.Label(root, text='Hoặc tiếp tục phiên đã lưu:').pack(anchor='w', padx=10)
    resume = ttk.Combobox(root, values=[p.parent.name for p in sessions], state='readonly', width=70)
    resume.pack(fill='x', padx=10)
    chosen = []
    def start(existing=False):
        try:
            if existing:
                if resume.current() < 0:
                    raise ValueError('Chọn phiên đã lưu.')
                path = sessions[resume.current()].parent
            else:
                if pick.current() < 0:
                    raise ValueError('Chọn văn bản.')
                config = core.ROOT/('config/units_DRAFT_REVIEW.json' if preview.get() else 'config/units.json')
                path = core.prepare_session(docs[pick.current()]['document_id'], config, preview.get())
            chosen.append(path)
            root.destroy()
        except (ValueError, OSError) as exc:
            messagebox.showerror('Chưa mở được', str(exc))
    tk.Button(root, text='Tạo đề xuất cho văn bản đã chọn', command=lambda: start(False)).pack(pady=8)
    tk.Button(root, text='Tiếp tục phiên', command=lambda: start(True)).pack()
    root.mainloop()
    return chosen[0] if chosen else None


def main():
    import sys
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reviewer-id', required=True)
    parser.add_argument('--session', type=Path)
    parser.add_argument('--prepare-document', default='')
    parser.add_argument('--units', type=Path, default=core.ROOT/'config/units_DRAFT_REVIEW.json')
    parser.add_argument('--preview-draft', action='store_true')
    args = parser.parse_args()
    if not args.reviewer_id.strip():
        raise ValueError('Cần mã người review.')
    if args.prepare_document:
        path = core.prepare_session(args.prepare_document, args.units, args.preview_draft)
        print(f'Phiên đề xuất: {path}')
        return
    path = args.session or launcher(args.reviewer_id)
    if path:
        import tkinter as tk
        session = core.Session(path)
        root = tk.Tk()
        try:
            app = WorkbenchApp(root, session, args.reviewer_id)
            root.mainloop()
        finally:
            if 'app' in locals():
                core.io.release_lock(app.lock)


if __name__ == '__main__':
    main()
