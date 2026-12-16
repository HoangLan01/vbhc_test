"""Mở màn hình đối soát nhãn/nhiệm vụ holdout; chỉ lưu bản draft riêng."""
import argparse
import json
import sys
from pathlib import Path

import holdout_adjudication_core as core
from holdout_workbench import Workbench


FIELD_LABELS = {'source_text': 'Trích dẫn', 'task_text': 'Nội dung', 'source_actor': 'Chủ thể',
                'actor_role': 'Vai trò', 'deadline_raw': 'Thời hạn gốc', 'deadline_iso': 'Ngày ISO',
                'deadline_type': 'Loại thời hạn', 'deliverable': 'Sản phẩm', 'commune_relevance': 'Cấp xã'}
REASONS = {'task_presence_disagreement': 'Khác có/không nhiệm vụ',
           'commune_scope_disagreement': 'Khác phạm vi cấp xã', 'task_records_differ': 'Khác bản ghi nhiệm vụ'}


class AdjudicationWorkbench(Workbench):
    def __init__(self, root, session, reviewer=''):
        self.queue_mode = 'mandatory'
        self.queue_document = None
        super().__init__(root, session, reviewer)
        from tkinter.scrolledtext import ScrolledText
        root.title('Holdout — đối soát A/B — bản draft')
        self.tabs.hide(self.qc_tab)
        self.tabs.tab(self.task_tab, text='ĐỐI SOÁT A/B — sửa bản cuối rồi chốt')
        nav = self.unit_tree.master
        self.ttk.Label(nav, text='Chọn văn bản để rà đủ trang.\nCác nút dưới mở hàng đợi xuyên văn bản.', padding=4).pack(before=self.unit_tree)
        for text, mode in [('Bất đồng bắt buộc', 'mandatory'), ('Rà trường các đoạn dương', 'positive'), ('Tất cả đoạn', 'all')]:
            self.ttk.Button(nav, text=text, command=lambda m=mode: self.change_queue(m)).pack(before=self.unit_tree, fill='x')
        self.comparison_tabs = {}
        for role in ['A', 'B']:
            frame = self.ttk.Frame(self.source_tabs)
            self.source_tabs.add(frame, text='Nhãn và nhiệm vụ ' + role)
            box = ScrolledText(frame, wrap='word', font=('Segoe UI', 11))
            box.pack(fill='both', expand=True)
            self.comparison_tabs[role] = box
        controls = self.ttk.Frame(root, padding=(8, 4))
        controls.pack(before=self.tabs, fill='x')
        self.ttk.Button(controls, text='Nạp toàn bộ A để sửa', command=lambda: self.load_side('A')).pack(side='left')
        self.ttk.Button(controls, text='Nạp toàn bộ B để sửa', command=lambda: self.load_side('B')).pack(side='left', padx=5)
        self.checked_fields = self.tk.BooleanVar(value=False)
        self.ttk.Checkbutton(controls, text='Đã rà nguồn và các trường, kể cả trường để trống',
                             variable=self.checked_fields).pack(side='left', padx=8)
        self.details = self.tk.StringVar()
        self.ttk.Label(root, textvariable=self.details, padding=(8, 3), wraplength=1400).pack(before=self.tabs, fill='x')
        self.reason.set('')
        # Các nút của Workbench gọi override no_task/finish_unit nên không tạo nhãn A/B.
        for child in self.tabs.master.winfo_children():
            if isinstance(child, self.ttk.Label) and 'QC + nhãn đoạn' in str(child.cget('text')):
                child.configure(text='Chốt bản sửa bằng Xong đoạn & tiếp; F5 chốt âm. Nạp A/B chỉ điền bản sửa. Mọi kết quả là draft, chưa approved.')
        self.refresh_units(keep=True)
        self.refresh_status()

    def queue_keys(self):
        return [u['annotation_unit_id'] for u in self.session.active_units()
                if (self.queue_document is None or u['document_id'] == self.queue_document) and
                (self.queue_mode == 'all' or self.session.comparison[u['annotation_unit_id']][
                    'reason' if self.queue_mode == 'mandatory' else 'positive'])]

    def change_queue(self, mode):
        if self.before_switch():
            self.queue_mode = mode
            self.queue_document = None
            self.refresh_units()

    def select_document(self, event):
        if self.before_switch():
            self.queue_document = self.doc_ids[self.doc_combo.current()]
            self.queue_mode = 'all'
            self.refresh_units()
        elif self.current_unit:
            self.doc_combo.current(self.doc_ids.index(self.session.unit(self.current_unit)['document_id']))

    def refresh_units(self, keep=False):
        self.loading = True
        previous = self.current_unit
        self.unit_tree.delete(*self.unit_tree.get_children())
        keys = self.queue_keys()
        for i, key in enumerate(keys):
            unit = self.session.unit(key)
            label = self.session.state['labels']['A'].get(key, {})
            done = key in self.session.state['decisions']
            status = 'Đã chốt' if done else 'Tái dùng' if label.get('task_inventory_complete') and not self.session.comparison[key]['positive'] else 'Chờ rà'
            self.unit_tree.insert('', 'end', iid=key, text=f'{i+1}. {unit["source_locations"]}', values=(status,))
        target = previous if keep and previous in keys else next((k for k in keys
            if k not in self.session.state['decisions']), keys[0] if keys else None)
        if target:
            self.unit_tree.selection_set(target)
            self.unit_tree.see(target)
        self.loading = False
        if target:
            self.load_unit(target)
        else:
            self.current_unit = None
            self.task_tree.delete(*self.task_tree.get_children())

    def load_unit(self, key):
        super().load_unit(key)
        unit = self.session.unit(key)
        self.doc_combo.current(self.doc_ids.index(unit['document_id']))
        if self.session.tasks(key):
            self.populate_task(self.session.tasks(key)[0])
        if not hasattr(self, 'comparison_tabs'):
            return
        for role, box in self.comparison_tabs.items():
            label = self.session.independent['labels'][role][key]
            box.configure(state='normal')
            box.delete('1.0', 'end')
            box.insert('end', f'Người {role}: {label["annotator_id"]} | Nhãn {label["task_present"]}/{label["commune_relevance"]}\n'
                       f'Ghi chú: {label.get("notes", "")}\n\n')
            ts = self.session.original_tasks(key, role)
            if not ts:
                box.insert('end', 'Không có nhiệm vụ.\n')
            for i, task in enumerate(ts, 1):
                box.insert('end', f'Nhiệm vụ {i} | {task["task_id"]}\n')
                for field, title in FIELD_LABELS.items():
                    box.insert('end', title + ': ' + (task['fields'].get(field) or '[trống — cần kiểm tra nguồn]') + '\n')
                box.insert('end', '\n')
            box.configure(state='disabled')
        self.checked_fields.set(False)
        self.reason.set('')
        item = self.session.comparison[key]
        why = REASONS.get(item['reason'], 'A/B đồng thuận — rà các trường/nguồn khi cần')
        pairs = {r: self.session.independent['labels'][r][key] for r in ['A', 'B']}
        summary = ' / '.join(f'{r}: {pairs[r]["task_present"]},{pairs[r]["commune_relevance"]} '
                             f'({len(self.session.original_tasks(key, r))} NV)' for r in ['A', 'B'])
        self.details.set(f'{Path(self.session.documents[unit["document_id"]]["filename"]).name} | {key} | {why} | {summary} | '
                         f'Bản sửa đang dựa trên: {self.session.state["seed_origins"].get(key, "edited")}')

    def refresh_status(self):
        p = self.session.progress()
        self.status.set(f'Đối soát {p["mandatory_done"]}/{p["mandatory_total"]} | '
                        f'Rà trường {p["positive_fields_done"]}/{p["positive_fields_total"]} | '
                        f'Rà đủ trang {p["documents_checked"]}/{p["documents"]}')

    def refresh_tasks(self):
        super().refresh_tasks()
        for task in self.session.tasks(self.current_unit):
            self.task_tree.item(task['task_id'], values=(
                'Đã lưu trường' if task['label_status'] == 'reviewed_draft' else 'Cần lưu trường',))

    def mark_dirty(self, *args):
        super().mark_dirty(*args)
        if not self.loading and hasattr(self, 'checked_fields'):
            self.checked_fields.set(False)

    def run(self, action):
        result = super().run(action)
        if result[0] and hasattr(self, 'checked_fields'):
            self.checked_fields.set(False)
        return result

    def load_side(self, role):
        if self.current_unit and self.before_switch():
            if not self.messagebox.askyesno('Nạp lại bản sửa', f'Nạp toàn bộ nhiệm vụ {role} vào bản sửa của đoạn này? '
                                           'Bản sửa trước được giữ trong backup; nhãn A/B gốc giữ nguyên.'):
                return
            key = self.current_unit
            if self.run(lambda: self.session.load_side(key, role, self.reviewer_id(), 'Nạp bản ' + role + ' để đối chiếu nguồn.'))[0]:
                self.refresh_units(keep=True)

    def finish_unit(self):
        if self.current_unit and self.before_switch():
            if self.run(lambda: self.session.adjudicate(self.current_unit, self.reviewer_id(), self.reason.get(),
                                                        self.checked_fields.get()))[0]:
                self.next_unit()

    def no_task(self):
        if self.current_unit and self.before_switch():
            if self.run(lambda: self.session.adjudicate(self.current_unit, self.reviewer_id(), self.reason.get(),
                                                        self.checked_fields.get(), no_tasks=True))[0]:
                self.next_unit()

    def next_unit(self):
        keys = self.queue_keys()
        start = keys.index(self.current_unit) if self.current_unit in keys else -1
        for delta in range(1, len(keys) + 1):
            key = keys[(start + delta) % len(keys)]
            if key not in self.session.state['decisions']:
                self.current_unit = key
                self.refresh_units(keep=True)
                return
        self.refresh_units(keep=True)
        self.messagebox.showinfo('Đã chốt hàng đợi', 'Hàng đợi này đã xong. Tiếp tục rà trường các đoạn dương và đủ trang từng văn bản; xuất draft để nghiệm thu.')

    def export(self):
        if self.before_switch():
            ok, path = self.run(self.session.export)
            if ok:
                self.messagebox.showinfo('Đã xuất draft đối soát', str(path) + '\nKèm bảng trạng thái/lý do và độ phủ. Chưa phê duyệt gold.')


def main():
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, default=core.human.DEFAULT_BATCH)
    parser.add_argument('--adjudicator-id', default='')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--export-draft', action='store_true')
    args = parser.parse_args()
    path = args.batch / core.human.DIRECTORY / core.FOLDER
    if args.check and not path.exists():
        source = core.human.Session(args.batch / core.human.DIRECTORY / core.human.FOLDER)
        queue = core.compare(source)
        print(json.dumps(dict(adjudication_created=False, mandatory_total=sum(bool(q['reason']) for q in queue.values()),
                             positive_fields_total=sum(q['positive'] for q in queue.values())), indent=2))
        return
    path = core.initialize(args.batch)
    session = core.Session(path)
    if args.check or args.prepare:
        print(json.dumps(dict(path=str(path), **session.progress()), ensure_ascii=False, indent=2))
        return
    session.open()
    try:
        if args.export_draft:
            print(session.export())
        else:
            import tkinter as tk
            root = tk.Tk()
            AdjudicationWorkbench(root, session, args.adjudicator_id)
            root.mainloop()
    finally:
        session.close()


if __name__ == '__main__':
    main()
