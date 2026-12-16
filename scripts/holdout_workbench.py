"""Giao diện QC theo nhóm và gán nhiệm vụ holdout trong cùng một phiên."""
import argparse
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import holdout_annotation_core as core
from review_near_duplicates import SourcePanel


class Workbench:
    def __init__(self, root, session, reviewer=''):
        import tkinter as tk
        from tkinter import ttk, messagebox, simpledialog
        from tkinter.scrolledtext import ScrolledText
        self.tk, self.ttk, self.messagebox, self.simpledialog = tk, ttk, messagebox, simpledialog
        self.root, self.session = root, session
        self.machine_mode = bool(session.manifest.get('machine_predictions_used'))
        self.loading = False
        self.task_dirty = False
        self.task_id = None
        self.current_unit = None
        self.anchors = []
        self.selected_evidence = {}
        self.current_group = 0
        self.groups = session.groups()
        root.title('TRAIN/DEV — kiểm tra đề xuất nhiệm vụ' if self.machine_mode else 'Holdout — QC và gán nhiệm vụ — người ' + session.role)
        root.geometry(f'{min(1540, root.winfo_screenwidth()-60)}x{min(1000, root.winfo_screenheight()-90)}')
        root.minsize(1120, 720)
        ttk.Style().configure('TLabel', font=('Segoe UI', 10))
        ttk.Style().configure('TButton', font=('Segoe UI', 10))
        header = ttk.Frame(root, padding=8)
        header.pack(fill='x')
        self.status = tk.StringVar()
        ttk.Label(header, textvariable=self.status, font=('Segoe UI', 12, 'bold')).pack(side='left')
        ttk.Label(header, text='Người duyệt:').pack(side='left', padx=(18, 5))
        self.reviewer = tk.StringVar(value=reviewer)
        ttk.Entry(header, textvariable=self.reviewer, width=14).pack(side='left')
        ttk.Button(header, text='Xuất nhãn/task draft', command=self.export).pack(side='right')
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill='both', expand=True, padx=8)
        self.qc_tab, self.task_tab = ttk.Frame(self.tabs), ttk.Frame(self.tabs)
        self.tabs.add(self.qc_tab, text='QC theo nhóm — duyệt nhiều vị trí')
        self.tabs.add(self.task_tab, text='GÁN NHIỆM VỤ — làm ngay, không cần chờ QC hết')
        if self.machine_mode:
            self.tabs.tab(self.task_tab, text='ĐỀ XUẤT MÁY ĐÃ ĐIỀN — kiểm tra, sửa, xác nhận')
            self.tabs.hide(self.qc_tab)
        adapter = SimpleNamespace(documents=session.documents, metadata={},
            partition={k:dict(preparation_role='legacy_'+d.get('split','train')) for k,d in session.documents.items()} if self.machine_mode else {},
            reserved=set() if self.machine_mode else set(session.documents), exposure_aliases={}, source=session.source)
        self.adapter = adapter

        qc_body = ttk.Panedwindow(self.qc_tab, orient='horizontal')
        qc_body.pack(fill='both', expand=True)
        left, middle = ttk.Frame(qc_body, width=260), ttk.Frame(qc_body, width=520)
        qc_body.add(left, weight=0)
        qc_body.add(middle, weight=1)
        ttk.Label(left, text='Nhóm giống chữ; kiểm tra các ngữ cảnh trước khi duyệt.', wraplength=250).pack(fill='x', pady=5)
        self.group_tree = ttk.Treeview(left, columns=('count',), show='tree headings', selectmode='browse')
        self.group_tree.heading('#0', text='Nội dung')
        self.group_tree.column('#0', width=195)
        self.group_tree.heading('count', text='Chờ/tổng')
        self.group_tree.column('count', width=65)
        self.group_tree.pack(fill='both', expand=True)
        self.group_tree.bind('<<TreeviewSelect>>', self.select_group)
        self.group_text = tk.StringVar()
        ttk.Label(middle, textvariable=self.group_text, wraplength=650, font=('Segoe UI', 11, 'bold')).pack(fill='x', pady=6)
        self.occurrences = ttk.Treeview(middle, columns=('doc', 'loc', 'status'), show='headings', height=8, selectmode='extended')
        for key, text, width in [('doc', 'Văn bản', 260), ('loc', 'Nguồn', 130), ('status', 'QC', 90)]:
            self.occurrences.heading(key, text=text)
            self.occurrences.column(key, width=width)
        self.occurrences.pack(fill='x')
        self.occurrences.bind('<<TreeviewSelect>>', self.select_occurrence)
        self.qc_context = ScrolledText(middle, height=12, wrap='word', font=('Segoe UI', 11))
        self.qc_context.pack(fill='both', expand=True, pady=5)
        self.qc_checked = tk.BooleanVar(value=False)
        ttk.Checkbutton(middle, text='Đã xem nguồn/ngữ cảnh các vị trí đang chọn', variable=self.qc_checked).pack(anchor='w')
        self.qc_reason = tk.StringVar(value='Giữ ranh giới đoạn sau khi đối chiếu nguồn; không tự suy nhãn nhiệm vụ.')
        ttk.Combobox(middle, textvariable=self.qc_reason, values=[
            'Giữ ranh giới đoạn sau khi đối chiếu nguồn; không tự suy nhãn nhiệm vụ.',
            'Các vị trí đã chọn không có nhiệm vụ, đã kiểm tra từng ngữ cảnh.',
            'Các mảnh liền nhau nối thành một đơn vị ngữ nghĩa.',
            'Một đoạn gồm nhiều đơn vị có thể tách riêng.',
            'Cần đối chiếu thêm PDF/OCR trước khi chốt.']).pack(fill='x', pady=5)
        row = ttk.Frame(middle)
        row.pack(fill='x')
        ttk.Button(row, text='Chọn cả nhóm', command=lambda: self.occurrences.selection_set(self.occurrences.get_children())).pack(side='left')
        ttk.Button(row, text='Giữ các mục chọn', command=lambda: self.qc_decide(False)).pack(side='left', padx=4)
        ttk.Button(row, text='Giữ + không có nhiệm vụ', command=lambda: self.qc_decide(True)).pack(side='left')
        row = ttk.Frame(middle)
        row.pack(fill='x', pady=5)
        ttk.Button(row, text='Ghép với trước', command=lambda: self.merge_neighbor(-1)).pack(side='left')
        ttk.Button(row, text='Ghép với sau', command=lambda: self.merge_neighbor(1)).pack(side='left', padx=4)
        ttk.Button(row, text='Tách đoạn', command=self.split_unit).pack(side='left')
        ttk.Button(row, text='Cần kiểm tra nguồn', command=self.source_issue).pack(side='left', padx=4)
        ttk.Button(row, text='Nhóm chưa xong tiếp', command=self.next_group).pack(side='left')
        self.qc_pdf = SourcePanel(qc_body, adapter, 'PDF nguồn')
        qc_body.add(self.qc_pdf.frame, weight=1)

        task_body = ttk.Panedwindow(self.task_tab, orient='horizontal')
        task_body.pack(fill='both', expand=True)
        nav, source, editor = ttk.Frame(task_body, width=240), ttk.Frame(task_body, width=600), ttk.Frame(task_body, width=520)
        task_body.add(nav, weight=0)
        task_body.add(source, weight=1)
        task_body.add(editor, weight=1)
        self.doc_ids = list(session.documents)
        self.doc_var = tk.StringVar()
        self.doc_combo = ttk.Combobox(nav, textvariable=self.doc_var, state='readonly', values=[session.documents[k]['filename'].split('\\')[-1].split('/')[-1] for k in self.doc_ids], width=32)
        self.doc_combo.pack(fill='x', pady=5)
        self.doc_combo.bind('<<ComboboxSelected>>', self.select_document)
        self.unit_tree = ttk.Treeview(nav, columns=('done',), show='tree headings', selectmode='browse')
        self.unit_tree.heading('#0', text='Đoạn nguồn')
        self.unit_tree.column('#0', width=170)
        self.unit_tree.heading('done', text='Trạng thái')
        self.unit_tree.column('done', width=80)
        self.unit_tree.pack(fill='both', expand=True)
        self.unit_tree.bind('<<TreeviewSelect>>', self.select_unit)
        ttk.Button(nav, text='Đoạn chưa xong tiếp', command=self.next_unit).pack(fill='x', pady=5)
        ttk.Button(nav, text='Mở lại nhãn đoạn để sửa', command=self.reopen_unit).pack(fill='x', pady=3)
        if not self.machine_mode:
            ttk.Button(nav, text='Đã rà đủ trang và hết nhiệm vụ của văn bản', command=self.document_done).pack(fill='x')
        self.source_tabs = ttk.Notebook(source)
        self.source_tabs.pack(fill='both', expand=True)
        text_frame = ttk.Frame(self.source_tabs)
        self.source_tabs.add(text_frame, text='Nguồn chữ — bôi chọn rồi điền trường')
        self.full_context = tk.BooleanVar(value=False)
        ttk.Checkbutton(text_frame, text='Toàn văn cùng tài liệu', variable=self.full_context, command=self.render_source).pack(anchor='w')
        self.raw_text = ScrolledText(text_frame, wrap='word', font=('Segoe UI', 11))
        self.raw_text.pack(fill='both', expand=True)
        self.raw_text.tag_configure('current', background='#fff4be')
        self.task_pdf = SourcePanel(self.source_tabs, adapter, 'PDF nguồn')
        self.source_tabs.add(self.task_pdf.frame, text='PDF gốc')
        selection_buttons = ttk.Frame(source)
        selection_buttons.pack(fill='x', pady=5)
        for field, label in [('source_text', 'Trích dẫn'), ('task_text', 'Nội dung'), ('source_actor', 'Chủ thể'),
                             ('deadline_raw', 'Thời hạn'), ('deliverable', 'Sản phẩm')]:
            ttk.Button(selection_buttons, text='Chọn → ' + label, command=lambda k=field: self.copy_selected(k)).pack(side='left', padx=2)

        task_buttons = ttk.Frame(editor)
        task_buttons.pack(fill='x', pady=4)
        ttk.Button(task_buttons, text='Thêm nhiệm vụ', command=self.new_task).pack(side='left')
        ttk.Button(task_buttons, text='Tách NV', command=self.split_tasks).pack(side='left', padx=3)
        ttk.Button(task_buttons, text='Gộp NV chọn', command=self.merge_tasks).pack(side='left')
        ttk.Button(task_buttons, text='Loại NV chọn', command=self.delete_tasks).pack(side='left', padx=3)
        self.task_tree = ttk.Treeview(editor, columns=('state',), show='tree headings', selectmode='extended', height=4)
        self.task_tree.heading('#0', text='Nhiệm vụ trong đoạn hiện tại')
        self.task_tree.column('#0', width=350)
        self.task_tree.heading('state', text='Trường')
        self.task_tree.column('state', width=90)
        self.task_tree.pack(fill='x')
        self.task_tree.bind('<<TreeviewSelect>>', self.select_task)
        form = ttk.Frame(editor, padding=6)
        form.pack(fill='both', expand=True)
        self.fields = {}
        labels = {'source_text': 'Trích dẫn nguyên văn *', 'task_text': 'Nội dung nhiệm vụ *', 'source_actor': 'Chủ thể được nêu',
                  'actor_role': 'Vai trò chủ thể', 'deadline_raw': 'Thời hạn nguyên văn', 'deadline_iso': 'Ngày ISO (nếu đủ năm)',
                  'deadline_type': 'Loại thời hạn', 'deliverable': 'Sản phẩm được nêu', 'commune_relevance': 'Thuộc cấp xã? *'}
        for i, key in enumerate(core.FIELDS):
            ttk.Label(form, text=labels[key]).grid(row=i, column=0, sticky='nw', pady=4)
            if key in {'source_text', 'task_text'}:
                widget = tk.Text(form, height=3, wrap='word', font=('Segoe UI', 10))
                widget.bind('<<Modified>>', self.text_changed)
            else:
                variable = tk.StringVar()
                variable.trace_add('write', self.mark_dirty)
                values = {'actor_role': ['', 'chủ trì', 'phối hợp', 'thông tin', 'không rõ'],
                          'deadline_type': ['', 'trước ngày', 'chậm nhất', 'định kỳ', 'trong khoảng', 'không rõ'],
                          'commune_relevance': ['', '0', '1']}.get(key)
                widget = ttk.Combobox(form, textvariable=variable, values=values, state='readonly') if values is not None else ttk.Entry(form, textvariable=variable)
                widget.variable = variable
            widget.grid(row=i, column=1, sticky='ew', padx=6, pady=4)
            self.fields[key] = widget
        form.columnconfigure(1, weight=1)
        ttk.Button(editor, text='Dùng chữ của đoạn hiện tại làm trích dẫn/nội dung', command=self.copy_current).pack(fill='x', pady=3)
        self.reason = tk.StringVar(value='Đã đối chiếu trích dẫn, các trường và phạm vi với nguồn.')
        ttk.Label(editor, text='Lý do/xác nhận (có thể sửa):').pack(anchor='w')
        ttk.Entry(editor, textvariable=self.reason).pack(fill='x', pady=3)
        ttk.Label(editor, text='Trường không được nêu: để trống. Chưa gợi ý phòng; danh mục phòng cần được xác nhận riêng.', wraplength=550).pack(fill='x')
        bottom = ttk.Frame(editor)
        bottom.pack(fill='x', pady=8)
        ttk.Button(bottom, text='F5: giữ đoạn / KHÔNG nhiệm vụ', command=self.no_task).pack(side='left')
        ttk.Button(bottom, text='Lưu NV (Ctrl+S)', command=self.save_task).pack(side='left', padx=4)
        ttk.Button(bottom, text='Xong đoạn & tiếp', command=self.finish_unit).pack(side='left')
        footer = ('Đề xuất luật cục bộ, cần kiểm tra từng task/trường. Nhãn unit cũ chỉ để tham chiếu; chưa là gold task. Chỉ TRAIN/DEV, holdout giữ nguyên.'
                  if self.machine_mode else 'QC + nhãn đoạn + trường nhiệm vụ dùng chung nguồn và lịch sử. Chỉ lưu draft của vai trò hiện tại; không chạy AI trên holdout.')
        ttk.Label(root, text=footer, padding=8).pack(fill='x')
        root.bind('<F5>', lambda e: self.no_task() if self.tabs.select() == str(self.task_tab) else None)
        root.bind('<Control-s>', lambda e: self.save_task() if self.tabs.select() == str(self.task_tab) else None)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.refresh_groups()
        pending = next((u for u in session.active_units() if not session.state['labels'][session.role].get(u['annotation_unit_id'], {}).get('task_inventory_complete')), None)
        self.doc_combo.current(self.doc_ids.index(pending['document_id']) if pending else 0)
        self.refresh_units()
        self.refresh_status()
        # Cho bắt đầu gán task ngay; QC các ngoại lệ vẫn có thể xử lý ở tab bên cạnh.
        self.tabs.select(self.task_tab)

    def error(self, exc):
        self.messagebox.showerror('Chưa lưu được', str(exc))

    def run(self, action):
        try:
            value = action()
            self.refresh_status()
            return True, value
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)
            return False, None

    def refresh_status(self):
        p = self.session.progress()
        prefix = f'Máy đề xuất {p.get("pending_machine_tasks",0)} còn chờ' if self.machine_mode else f'Người {p["role"]}'
        self.status.set(f'{prefix} | Đoạn đã có nhãn {p["units_completed"]}/{p["units"]} | '
                        f'NV đã lưu {p["tasks_reviewed"]} | QC còn {p["qc_pending"]}/{p["qc_total"]}')

    def reviewer_id(self):
        value = self.reviewer.get().strip()
        if not value:
            raise ValueError('Nhập mã người duyệt thực của mình.')
        return value

    def refresh_groups(self):
        self.loading = True
        self.group_tree.delete(*self.group_tree.get_children())
        for i, (text, ids) in enumerate(self.groups):
            pending = sum(self.session.state['qc'][k]['status'] in {'pending', 'needs_source_check'} for k in ids)
            self.group_tree.insert('', 'end', iid=str(i), text=text[:65], values=(f'{pending}/{len(ids)}',))
        if self.groups:
            self.group_tree.selection_set(str(self.current_group))
        self.loading = False
        self.show_group()

    def select_group(self, event):
        selected = self.group_tree.selection()
        if self.loading or not selected:
            return
        self.current_group = int(selected[0])
        self.show_group()

    def show_group(self):
        if not self.groups:
            return
        text, ids = self.groups[self.current_group]
        self.group_text.set(f'Nhóm {self.current_group+1}/{len(self.groups)}: {text}')
        self.occurrences.delete(*self.occurrences.get_children())
        for key in ids:
            row = self.session.source_units[key]
            name = Path(self.session.documents[row['document_id']]['filename']).name
            self.occurrences.insert('', 'end', iid=key, values=(name, row['source_locations'], self.session.state['qc'][key]['status']))
        self.qc_checked.set(False)
        if ids:
            self.occurrences.selection_set(ids[0])

    def select_occurrence(self, event):
        self.qc_checked.set(False)
        ids = list(self.occurrences.selection())
        if not ids:
            return
        self.qc_origin = ids[0]
        row = self.session.source_units[ids[0]]
        source = [r for r in self.session.source_units.values() if r['document_id'] == row['document_id']]
        pos = next(i for i, r in enumerate(source) if r['annotation_unit_id'] == ids[0])
        self.qc_context.configure(state='normal')
        self.qc_context.delete('1.0', 'end')
        for r in source[max(0, pos-2):pos+3]:
            marker = '>>> ĐOẠN ĐANG XEM' if r['annotation_unit_id'] == ids[0] else 'Ngữ cảnh'
            self.qc_context.insert('end', f'{marker} | {r["source_locations"]}\n{r["unit_text"]}\n\n')
        self.qc_context.configure(state='disabled')
        self.show_pdf(self.qc_pdf, row)

    def show_pdf(self, panel, unit):
        page = re.search(r'page:(\d+)', unit['source_locations'])
        target = int(page[1]) - 1 if page else 0
        if getattr(panel, 'document_id', None) == unit['document_id'] and panel.page == target:
            return
        panel.show(unit['document_id'])
        if page:
            panel.page = target
            panel.render()

    def qc_decide(self, negative):
        if not self.before_switch():
            return
        def action():
            ids = list(self.occurrences.selection())
            if negative:
                reason = self.qc_reason.get()
                if reason.startswith('Giữ ranh giới đoạn sau khi đối chiếu nguồn;'):
                    reason = 'Người duyệt xác nhận các vị trí đang chọn không có nhiệm vụ sau khi kiểm tra nguồn/ngữ cảnh.'
                self.session.finish_units(ids, self.reviewer_id(), reason, True, self.qc_checked.get())
            else:
                self.session.mark_qc(ids, 'keep', self.reviewer_id(), self.qc_reason.get(), self.qc_checked.get())
        if self.run(action)[0]:
            self.refresh_groups()
            self.refresh_units(keep=True)
            if all(self.session.state['qc'][k]['status'] not in {'pending', 'needs_source_check'} for k in self.groups[self.current_group][1]):
                self.next_group()

    def source_issue(self):
        if not self.before_switch():
            return
        ids = list(self.occurrences.selection())
        if self.run(lambda: self.session.mark_qc(ids, 'needs_source_check', self.reviewer_id(),
                                                self.qc_reason.get(), self.qc_checked.get()))[0]:
            self.refresh_groups()

    def next_group(self):
        for delta in range(1, len(self.groups)+1):
            index = (self.current_group + delta) % len(self.groups)
            if any(self.session.state['qc'][k]['status'] in {'pending', 'needs_source_check'} for k in self.groups[index][1]):
                self.current_group = index
                self.refresh_groups()
                return

    def qc_active_unit(self):
        key = getattr(self, 'qc_origin', None)
        if key is None:
            raise ValueError('Chọn một vị trí nguồn để tách/ghép.')
        return self.session.unit(key)

    def merge_neighbor(self, delta):
        if not self.before_switch():
            return
        def action():
            unit = self.qc_active_unit()
            active = self.session.active_units(unit['document_id'])
            index = next(i for i, r in enumerate(active) if r['annotation_unit_id'] == unit['annotation_unit_id'])
            other = index + delta
            if not 0 <= other < len(active):
                raise ValueError('Không có đoạn liền kề theo hướng này.')
            chosen = sorted([index, other])
            preview = '\n\n'.join(active[i]['unit_text'] for i in chosen)
            if self.messagebox.askyesno('Xác nhận ghép ranh giới', 'Ghép đúng hai đoạn sau?\n\n' + preview[:2500]):
                return self.session.merge_units([active[i]['annotation_unit_id'] for i in chosen], self.reviewer_id(), self.qc_reason.get())
        if self.run(action)[0]:
            self.refresh_groups()
            self.refresh_units()

    def multiline(self, title, prompt, initial=''):
        dialog = self.tk.Toplevel(self.root)
        dialog.title(title)
        dialog.geometry('700x440')
        self.ttk.Label(dialog, text=prompt, wraplength=670, padding=8).pack(fill='x')
        text = self.tk.Text(dialog, wrap='word', font=('Segoe UI', 11))
        text.pack(fill='both', expand=True, padx=8)
        text.insert('1.0', initial)
        result = []
        def accept():
            result.append(text.get('1.0', 'end').strip())
            dialog.destroy()
        self.ttk.Button(dialog, text='Xác nhận', command=accept).pack(pady=8)
        dialog.transient(self.root)
        dialog.grab_set()
        self.root.wait_window(dialog)
        return result[0] if result else None

    def split_unit(self):
        if not self.before_switch():
            return
        def action():
            unit = self.qc_active_unit()
            answer = self.multiline('Tách đoạn nguồn', 'Mỗi phần một dòng, giữ nguyên toàn bộ chữ theo thứ tự. Chỉ xuống dòng tại ranh giới muốn tách.', unit['unit_text'])
            if answer is not None:
                self.session.split_unit(unit['annotation_unit_id'], [x.strip() for x in answer.splitlines() if x.strip()],
                                        self.reviewer_id(), self.qc_reason.get())
        if self.run(action)[0]:
            self.refresh_groups()
            self.refresh_units()

    def before_switch(self):
        if not self.task_dirty:
            return True
        answer = self.messagebox.askyesnocancel('Nhiệm vụ chưa lưu', 'Lưu nhiệm vụ đang nhập trước khi chuyển?')
        if answer is None:
            return False
        return self.save_task() if answer else True

    def select_document(self, event):
        if self.before_switch():
            self.refresh_units()
        elif self.current_unit:
            self.doc_combo.current(self.doc_ids.index(self.session.unit(self.current_unit)['document_id']))

    def refresh_units(self, keep=False):
        self.loading = True
        previous = self.current_unit
        self.unit_tree.delete(*self.unit_tree.get_children())
        doc = self.doc_ids[max(0, self.doc_combo.current())]
        units = self.session.active_units(doc)
        for i, row in enumerate(units):
            key = row['annotation_unit_id']
            label = self.session.state['labels'][self.session.role].get(key, {})
            state = 'Xong' if label.get('task_inventory_complete') else 'Chờ'
            self.unit_tree.insert('', 'end', iid=key, text=f'{i+1}. {row["unit_text"][:45]}', values=(state,))
        target = previous if keep and previous in self.unit_tree.get_children() else next((u['annotation_unit_id'] for u in units
            if not self.session.state['labels'][self.session.role].get(u['annotation_unit_id'], {}).get('task_inventory_complete')), units[0]['annotation_unit_id'])
        self.unit_tree.selection_set(target)
        self.unit_tree.see(target)
        self.loading = False
        self.load_unit(target)

    def select_unit(self, event):
        selected = self.unit_tree.selection()
        if self.loading or not selected or selected[0] == self.current_unit:
            return
        target = selected[0]
        if self.before_switch():
            self.load_unit(target)
        elif self.current_unit:
            self.loading = True
            self.unit_tree.selection_set(self.current_unit)
            self.loading = False

    def load_unit(self, key):
        self.current_unit = key
        self.render_source()
        self.refresh_tasks()
        self.new_task(force=True)
        if self.machine_mode and self.session.tasks(key):
            self.populate_task(self.session.tasks(key)[0])
        self.show_pdf(self.task_pdf, self.session.unit(key))

    def render_source(self):
        if self.current_unit is None:
            return
        unit = self.session.unit(self.current_unit)
        members = set(unit['member_segment_ids'].split(';'))
        source = [r for r in self.session.segments.values() if r['document_id'] == unit['document_id']]
        positions = [i for i, r in enumerate(source) if r['segment_id'] in members]
        selected = source if self.full_context.get() else source[max(0, min(positions)-2):max(positions)+3]
        self.raw_text.configure(state='normal')
        self.raw_text.delete('1.0', 'end')
        self.raw_text.insert('end', 'ĐOẠN HIỆN TẠI (đơn vị phân đoạn):\n' + unit['unit_text'] + '\n\nNGUỒN NGUYÊN VĂN / NGỮ CẢNH:\n\n')
        if self.machine_mode:
            original = self.session.source_units[self.session.state['units'][self.current_unit]['ranges'][0]['source_unit_id']]
            self.raw_text.insert('end', 'Nhãn unit đã duyệt: '+original.get('source_unit_task_present','')+'/'+original.get('source_unit_commune_relevance','')+
                                 '. Phạm vi từng task đang là gợi ý, cần kiểm tra riêng.\n\n')
        self.source_tags = {}
        for i, row in enumerate(selected):
            self.raw_text.insert('end', row['source_location'] + ' | ' + row['segment_id'] + '\n')
            start = self.raw_text.index('end-1c')
            self.raw_text.insert('end', row['segment_text'])
            end = self.raw_text.index('end-1c')
            tag = 'source_' + str(i)
            self.raw_text.tag_add(tag, start, end)
            self.source_tags[tag] = row['segment_id']
            if row['segment_id'] in members:
                self.raw_text.tag_add('current', start, end)
            self.raw_text.insert('end', '\n\n')
        self.raw_text.configure(state='disabled')

    def get_field(self, key):
        widget = self.fields[key]
        return widget.get('1.0', 'end').strip() if isinstance(widget, self.tk.Text) else widget.variable.get().strip()

    def set_field(self, key, value):
        widget = self.fields[key]
        if isinstance(widget, self.tk.Text):
            widget.delete('1.0', 'end')
            widget.insert('1.0', value)
            widget.edit_modified(False)
        else:
            widget.variable.set(value)

    def mark_dirty(self, *args):
        if not self.loading:
            self.task_dirty = True

    def text_changed(self, event):
        widget = event.widget
        if widget.edit_modified():
            self.mark_dirty()
            widget.edit_modified(False)

    def new_task(self, force=False):
        if not force and not self.before_switch():
            return
        self.loading = True
        self.task_id = None
        self.selected_evidence = {}
        for key in core.FIELDS:
            self.set_field(key, '')
        if self.current_unit:
            self.anchors = self.session.unit(self.current_unit)['member_segment_ids'].split(';')
        self.task_tree.selection_remove(self.task_tree.selection())
        self.loading = False
        self.task_dirty = False

    def copy_selected(self, field):
        try:
            first, last = self.raw_text.index('sel.first'), self.raw_text.index('sel.last')
            anchors = []
            refs = []
            for tag, segment in self.source_tags.items():
                ranges = self.raw_text.tag_ranges(tag)
                if ranges and self.raw_text.compare(first, '<', ranges[1]) and self.raw_text.compare(last, '>', ranges[0]):
                    anchors.append(segment)
                    left = first if self.raw_text.compare(first, '>', ranges[0]) else str(ranges[0])
                    right = last if self.raw_text.compare(last, '<', ranges[1]) else str(ranges[1])
                    a = self.raw_text.count(ranges[0], left, 'chars')
                    b = self.raw_text.count(ranges[0], right, 'chars')
                    refs.append(dict(segment_id=segment, start=a[0] if a else 0, end=b[0] if b else 0))
            if not anchors:
                raise ValueError('Bôi chọn chữ ở phần NGUỒN NGUYÊN VĂN phía dưới.')
            while refs:
                text = self.session.segments[refs[0]['segment_id']]['segment_text'][refs[0]['start']:refs[0]['end']]
                refs[0]['start'] += len(text) - len(text.lstrip())
                if refs[0]['start'] == refs[0]['end']:
                    refs.pop(0)
                else:
                    break
            while refs:
                text = self.session.segments[refs[-1]['segment_id']]['segment_text'][refs[-1]['start']:refs[-1]['end']]
                refs[-1]['end'] -= len(text) - len(text.rstrip())
                if refs[-1]['start'] == refs[-1]['end']:
                    refs.pop()
                else:
                    break
            if not refs:
                raise ValueError('Chọn cụm chữ có nội dung trong nguồn.')
            text = '\n'.join(self.session.segments[r['segment_id']]['segment_text'][r['start']:r['end']] for r in refs)
            self.anchors = list(dict.fromkeys(self.anchors + anchors))
            self.set_field(field, text)
            if field != 'task_text':
                self.selected_evidence[field] = refs
            self.task_dirty = True
        except (self.tk.TclError, ValueError) as exc:
            self.error(exc)

    def copy_current(self):
        if not self.current_unit:
            return
        unit = self.session.unit(self.current_unit)
        keys = unit['member_segment_ids'].split(';')
        self.anchors = keys
        self.selected_evidence = {}
        quote = '\n'.join(self.session.segments[k]['segment_text'] for k in keys)
        self.set_field('source_text', quote)
        self.set_field('task_text', unit['unit_text'])
        self.task_dirty = True

    def refresh_tasks(self):
        self.loading = True
        self.task_tree.delete(*self.task_tree.get_children())
        for task in self.session.tasks(self.current_unit):
            self.task_tree.insert('', 'end', iid=task['task_id'], text=task['fields']['task_text'][:80],
                                  values=('Đã duyệt' if task['label_status'] == 'reviewed_draft' else 'Đề xuất máy' if task['label_status'] == 'machine_suggested' else 'Cần chốt',))
        self.loading = False

    def select_task(self, event):
        ids = self.task_tree.selection()
        if self.loading or not ids or ids[0] == self.task_id:
            return
        target = ids[0]
        if not self.before_switch():
            return
        task = next(t for t in self.session.tasks(self.current_unit) if t['task_id'] == target)
        self.populate_task(task)

    def populate_task(self, task):
        self.loading = True
        self.task_id = task['task_id']
        for key in core.FIELDS:
            self.set_field(key, task['fields'].get(key, ''))
        self.anchors = list(task['anchor_segment_ids'])
        self.selected_evidence = dict(task['evidence'])
        self.task_tree.selection_set(task['task_id'])
        self.loading = False
        self.task_dirty = False

    def save_task(self):
        if not self.current_unit:
            return False
        ok, key = self.run(lambda: self.session.save_task(self.current_unit,
            {k: self.get_field(k) for k in core.FIELDS}, self.anchors, self.reviewer_id(), self.reason.get(), self.task_id,
            self.selected_evidence))
        if ok:
            self.task_id = key
            self.task_dirty = False
            self.refresh_tasks()
            self.loading = True
            self.task_tree.selection_set(key)
            self.loading = False
            if self.machine_mode:
                pending = next((t for t in self.session.tasks(self.current_unit)
                                if t['task_id'] != key and t['label_status'] != 'reviewed_draft'), None)
                if pending:
                    self.populate_task(pending)
            self.refresh_groups()
        return ok

    def no_task(self):
        if self.task_dirty and not self.messagebox.askyesno('Nhiệm vụ đang nhập', 'Bỏ phần chưa lưu và xác nhận đoạn này không có nhiệm vụ?'):
            return
        if self.run(lambda: self.session.finish_units([self.current_unit], self.reviewer_id(),
            'Người duyệt xác nhận giữ ranh giới đoạn và không có nhiệm vụ sau khi xem nguồn.', True, True))[0]:
            self.task_dirty = False
            self.refresh_groups()
            self.next_unit()

    def finish_unit(self):
        current = next((t for t in self.session.tasks(self.current_unit) if t['task_id'] == self.task_id), None)
        needs_save = self.task_dirty or (self.machine_mode and current and current['label_status'] != 'reviewed_draft')
        if needs_save and not self.save_task():
            return
        if self.run(lambda: self.session.finish_units([self.current_unit], self.reviewer_id(), self.reason.get(), False, True))[0]:
            self.next_unit()

    def next_unit(self):
        if not self.before_switch():
            return
        active = self.session.active_units()
        keys = [u['annotation_unit_id'] for u in active]
        start = keys.index(self.current_unit) if self.current_unit in keys else -1
        for delta in range(1, len(keys)+1):
            key = keys[(start+delta) % len(keys)]
            if not self.session.state['labels'][self.session.role].get(key, {}).get('task_inventory_complete'):
                self.doc_combo.current(self.doc_ids.index(self.session.unit(key)['document_id']))
                self.current_unit = key
                self.refresh_units(keep=True)
                return
        self.refresh_units(keep=True)
        self.messagebox.showinfo('Đã rà hết đoạn', 'Đã lưu nhãn/nhiệm vụ các đoạn. Kiểm tra đủ trang nguồn và xuất draft để đối soát.')

    def document_done(self):
        if not self.before_switch():
            return
        doc = self.doc_ids[self.doc_combo.current()]
        if self.messagebox.askyesno('Xác nhận độ phủ văn bản', 'Bạn đã mở và rà đủ các trang PDF, kể cả nhiệm vụ bị thiếu trong text/OCR?'):
            self.run(lambda: self.session.mark_document(doc, self.reviewer_id(), 'Đã rà toàn bộ trang nguồn và hết danh mục nhiệm vụ trong tài liệu.'))

    def reopen_unit(self):
        if self.current_unit and self.before_switch():
            if self.run(lambda: self.session.reopen_unit(self.current_unit, self.reviewer_id(), self.reason.get()))[0]:
                self.refresh_units(keep=True)

    def delete_tasks(self):
        ids = list(self.task_tree.selection())
        if ids and self.messagebox.askyesno('Loại nhiệm vụ', 'Loại các task đang chọn? Bản cũ và lịch sử vẫn được giữ.'):
            if self.run(lambda: self.session.delete_tasks(ids, self.reviewer_id(), self.reason.get()))[0]:
                self.refresh_tasks()
                self.new_task(force=True)

    def split_tasks(self):
        ids = list(self.task_tree.selection())
        if len(ids) != 1:
            self.error('Chọn đúng một nhiệm vụ để tách.')
            return
        answer = self.multiline('Tách nhiệm vụ', 'Mỗi nhiệm vụ con một dòng. Sau tách, cần chốt lại trích dẫn và các trường từng nhiệm vụ.', self.get_field('task_text'))
        if answer is not None and self.run(lambda: self.session.derive_tasks(ids, [s.strip() for s in answer.splitlines() if s.strip()], self.reviewer_id(), self.reason.get()))[0]:
            self.refresh_tasks()
            self.new_task(force=True)

    def merge_tasks(self):
        ids = list(self.task_tree.selection())
        if len(ids) < 2:
            self.error('Chọn ít nhất hai nhiệm vụ trong cùng đoạn.')
            return
        text = self.simpledialog.askstring('Gộp nhiệm vụ', 'Nhập nội dung nhiệm vụ sau gộp:', parent=self.root)
        if text and self.run(lambda: self.session.derive_tasks(ids, [text], self.reviewer_id(), self.reason.get()))[0]:
            self.refresh_tasks()
            self.new_task(force=True)

    def export(self):
        if self.before_switch():
            ok, path = self.run(self.session.export)
            if ok:
                self.messagebox.showinfo('Đã xuất draft', 'Đã xuất nhãn đoạn + nhiệm vụ + mapping của người ' + self.session.role + '\n' + str(path) + '\nChưa tự phê duyệt gold hoặc tạo số đo.')

    def close(self):
        if self.before_switch():
            self.root.destroy()


def main():
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, default=core.DEFAULT_BATCH)
    parser.add_argument('--role', choices=['A', 'B'], default='A')
    parser.add_argument('--reviewer-id', default='')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--export-draft', action='store_true')
    args = parser.parse_args()
    path = args.batch / core.DIRECTORY / core.FOLDER
    if args.check and not path.exists():
        result = core.check_parent(args.batch)
        print(json.dumps(dict(result, workbench_created=False), ensure_ascii=True, indent=2))
        return
    path = core.initialize(args.batch)
    session = core.Session(path, args.role)
    if args.check:
        print(json.dumps(session.progress(), ensure_ascii=True, indent=2))
        return
    session.open()
    try:
        if args.export_draft:
            print(session.export())
        else:
            import tkinter as tk
            root = tk.Tk()
            Workbench(root, session, args.reviewer_id)
            root.mainloop()
    finally:
        session.close()


if __name__ == '__main__':
    main()
