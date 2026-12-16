"""Tool điền sẵn: xem nguồn, chốt trường và phòng xử lý cùng một thao tác."""
import argparse
import json
import os
import sys
from pathlib import Path

import task_gold_core as core
import task_workbench_core as routing
from holdout_workbench import Workbench


class TaskGoldWorkbench(Workbench):
    default_reason = 'Đã đối chiếu nguồn, các trường kể cả trường trống, phạm vi và căn cứ phân phòng.'

    def __init__(self, root, session, reviewer=''):
        self.queue_mode, self.queue_document = 'pending', None
        if not session.progress()['pending_tasks'] and session.quality_issues():self.queue_mode='quality'
        self.routing_dirty = False
        self.preferred_as_of = session.state['default_routing_as_of']
        super().__init__(root, session, reviewer)
        from tkinter.scrolledtext import ScrolledText
        root.title('Nhiệm vụ và phân phòng — gold E3/E4 — bản review')
        root.geometry(f'{min(1840, root.winfo_screenwidth()-60)}x{min(1000, root.winfo_screenheight()-90)}+20+10')
        self.tabs.hide(self.qc_tab)
        self.tabs.tab(self.task_tab, text='TRƯỜNG NHIỆM VỤ + PHÂN PHÒNG — dùng lại dữ liệu đã có')
        nav = self.unit_tree.master
        for text, mode in [('Task/đoạn còn chờ', 'pending'), ('Chỉ các mục QC cần xử lý','quality'), ('Tất cả task đã lưu', 'tasks'), ('Toàn văn mọi đoạn', 'all')]:
            self.ttk.Button(nav, text=text, command=lambda m=mode:self.change_queue(m)).pack(before=self.unit_tree, fill='x')
        self.ttk.Button(nav, text='Khóa gold E3/E4 khi đã rà xong', command=self.freeze).pack(fill='x', pady=6)
        self.ttk.Button(nav, text='Ghép task qua các đoạn cùng văn bản', command=self.merge_document_tasks).pack(fill='x')
        self.ttk.Button(nav,text='Gộp các bản trùng hoàn toàn',command=self.consolidate_duplicates).pack(fill='x',pady=3)
        # Dùng lại bộ chọn span/PDF và editor, thêm cột phân phòng cạnh editor.
        body = self.task_tree.master.master
        for bar in self.source_tabs.master.winfo_children():
            if isinstance(bar,self.ttk.Frame):
                buttons=[b for b in bar.winfo_children() if isinstance(b,self.ttk.Button) and str(b.cget('text')).startswith('Chọn →')]
                for button in buttons:button.pack_forget()
                for i,button in enumerate(buttons):
                    button.grid(row=i//3,column=i%3,sticky='ew',padx=2,pady=2)
                if buttons:
                    for column in range(3):bar.columnconfigure(column,weight=1)
        for widget in self.task_tree.master.winfo_children():
            if isinstance(widget,self.ttk.Label) and 'Chưa gợi ý phòng' in str(widget.cget('text')):
                widget.configure(text='Trường trống: chỉ chốt khi đã rà nguồn không nêu. Phân phòng riêng ở cột bên cạnh.')
            if isinstance(widget,self.ttk.Frame):
                for button in widget.winfo_children():
                    if isinstance(button,self.ttk.Button):
                        if button.cget('text')=='Xong đoạn & tiếp':button.configure(text='Chốt task + phòng')
                        if button.cget('text')=='Lưu NV (Ctrl+S)':button.configure(text='Lưu trường tạm (Ctrl+S)')
        panel = self.ttk.Frame(body, width=350, padding=6)
        body.add(panel, weight=1)
        self.ttk.Label(panel, text='PHÒNG CHỦ TRÌ / PHỐI HỢP', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        self.ttk.Label(panel, text='Thời điểm phân luồng — khác ngày văn bản:').pack(anchor='w', pady=(8,2))
        self.as_of = self.tk.StringVar(value=self.preferred_as_of)
        self.ttk.Entry(panel, textvariable=self.as_of).pack(fill='x')
        self.as_of.trace_add('write', self.routing_changed)
        self.mode = self.tk.StringVar(value='assigned')
        for label, value in [('Giao phòng chủ trì', 'assigned'), ('Chưa đủ căn cứ chọn phòng', 'abstain'), ('Nhiệm vụ ngoài cấp xã', 'outside_scope')]:
            self.ttk.Radiobutton(panel, text=label, variable=self.mode, value=value, command=self.routing_changed).pack(anchor='w')
        self.unit_names = {'': ''} | {u['unit_id']:u['unit_id']+' — '+u['unit_name'] for u in session.config['units']}
        self.unit_choice = self.tk.StringVar()
        self.ttk.Label(panel, text='Phòng chủ trì (người duyệt quyết định):').pack(anchor='w', pady=(8,2))
        self.ttk.Combobox(panel, textvariable=self.unit_choice, values=list(self.unit_names.values()), state='readonly').pack(fill='x')
        self.unit_choice.trace_add('write', self.unit_changed)
        self.ttk.Label(panel, text='Phòng phối hợp (nếu có):').pack(anchor='w', pady=(7,2))
        self.cooperating = {}
        for unit in session.config['units']:
            variable = self.tk.BooleanVar(value=False)
            self.cooperating[unit['unit_id']] = variable
            self.ttk.Checkbutton(panel, text=unit['unit_name'], variable=variable, command=self.routing_changed).pack(anchor='w')
        self.ttk.Label(panel, text='Căn cứ chức năng và phần việc giao phòng:').pack(anchor='w', pady=(8,2))
        self.basis = ScrolledText(panel, height=6, wrap='word', font=('Segoe UI', 10))
        self.basis.pack(fill='x')
        self.basis.bind('<<Modified>>', self.basis_changed)
        buttons = self.ttk.Frame(panel)
        buttons.pack(fill='x', pady=4)
        self.ttk.Button(buttons, text='Gợi ý từ nội dung', command=self.show_suggestion).pack(side='left')
        self.ttk.Button(buttons, text='Mở tài liệu phòng', command=self.open_unit_source).pack(side='left', padx=3)
        self.ttk.Button(panel,text='Điền đề xuất sửa trường QC — chưa chốt',command=self.fill_qc_proposals).pack(fill='x',pady=3)
        self.suggestion_text = ScrolledText(panel, height=8, wrap='word', font=('Segoe UI', 10), state='disabled')
        self.suggestion_text.pack(fill='both', expand=True)
        self.review_checked = self.tk.BooleanVar(value=False)
        self.ttk.Checkbutton(panel, text='Đã rà nguồn, trường trống, đủ task\ntrong đoạn và căn cứ phòng',
            variable=self.review_checked).pack(anchor='w', pady=6)
        self.ttk.Button(panel, text='CHỐT TRƯỜNG + PHÒNG & TIẾP', command=self.finish_unit).pack(fill='x', pady=5)
        self.ttk.Label(panel, text='Gợi ý máy chưa phải nhãn phòng. Chốt bằng mã người thật và lý do ở cột trường.', wraplength=330).pack(fill='x')
        for child in self.tabs.master.winfo_children():
            if isinstance(child, self.ttk.Label) and 'QC + nhãn đoạn' in str(child.cget('text')):
                child.configure(text='Dùng lại task/nhãn cũ; Ctrl+S lưu trường tạm. Chốt trường + phòng để review. Nguồn/nhãn đoạn đã khóa giữ nguyên; E5 cần rà đủ PDF.')
        self.fields['commune_relevance'].variable.trace_add('write', self.scope_changed)
        self.reason.set('')
        root.bind('<Control-Return>', lambda event:self.finish_unit())
        self.refresh_units(keep=True)
        self.refresh_status()

    def routing_changed(self, *args):
        if not self.loading and hasattr(self, 'review_checked'):
            self.routing_dirty = True
            self.review_checked.set(False)
            self.preferred_as_of = self.as_of.get().strip()

    def mark_dirty(self, *args):
        super().mark_dirty(*args)
        if not self.loading and hasattr(self, 'review_checked'):
            self.review_checked.set(False)

    def before_switch(self):
        if self.routing_dirty:
            if not self.messagebox.askyesno('Phân phòng chưa chốt', 'Phần phân phòng chưa chốt sẽ không được lưu. Bỏ phần này và chuyển? Dùng nút Chốt trường + phòng để lưu đầy đủ.'):
                return False
            self.routing_dirty = False
        return super().before_switch()

    def new_task(self, force=False):
        if not force and not self.before_switch():return
        super().new_task(force=True)
        if hasattr(self, 'review_checked'):
            self.loading=True
            self.mode.set('assigned');self.unit_choice.set('')
            for var in self.cooperating.values():var.set(False)
            self.basis.delete('1.0','end');self.basis.edit_modified(False)
            self.reason.set(self.default_reason)
            self.loading=False;self.review_checked.set(False);self.routing_dirty=False

    def basis_changed(self, event):
        if self.basis.edit_modified():
            self.routing_changed()
            self.basis.edit_modified(False)

    def selected_unit(self):
        return next((key for key,value in self.unit_names.items() if value==self.unit_choice.get()), '')

    def unit_changed(self, *args):
        self.routing_changed()
        if self.loading or not hasattr(self, 'basis'):
            return
        key = self.selected_unit()
        self.basis.delete('1.0','end')
        if key:
            unit = next(u for u in self.session.config['units'] if u['unit_id']==key)
            self.basis.insert('1.0', unit['authority_source'])
            self.cooperating[key].set(False)
        self.basis.edit_modified(False)

    def scope_changed(self, *args):
        if not self.loading and hasattr(self, 'mode'):
            self.mode.set('outside_scope' if self.get_field('commune_relevance')=='0' else 'assigned')
            if self.mode.get()=='outside_scope':
                self.unit_choice.set('')
                for variable in self.cooperating.values():variable.set(False)

    def refresh_status(self):
        p = self.session.progress()
        self.status.set(f'Trường {p["fields_reviewed"]}/{p["tasks"]} | Phòng {p["routing_reviewed"]}/{p["tasks"]} | '
                        f'QC {p["quality_issues"]} | Đoạn {p["units_completed"]}/{p["units"]} | Đủ trang PDF {p["documents_checked"]}/{p["documents"]}')

    def queue_keys(self):
        tasks = self.session.tasks()
        pending = {k for t in tasks if not self.session.field_done(t) or not self.session.route_done(t) for k in self.session.related_units(t)}
        with_tasks = {k for t in tasks for k in self.session.related_units(t)}
        quality={key for issue in self.session.quality_issues() for key in issue['unit_ids']}
        selected=quality if self.queue_mode=='quality' else pending if self.queue_mode=='pending' else with_tasks
        return [u['annotation_unit_id'] for u in self.session.active_units()
            if (self.queue_document is None or u['document_id']==self.queue_document) and
            (self.queue_mode=='all' or u['annotation_unit_id'] in selected or
             (self.queue_mode=='pending' and not self.session.state['labels']['A'].get(u['annotation_unit_id'],{}).get('task_inventory_complete')))]

    def change_queue(self, mode):
        if self.before_switch():
            self.queue_mode, self.queue_document = mode, None
            self.refresh_units()

    def select_document(self, event):
        if self.before_switch():
            self.queue_mode, self.queue_document = 'all', self.doc_ids[self.doc_combo.current()]
            self.refresh_units()

    def refresh_units(self, keep=False):
        self.loading = True
        previous = self.current_unit
        self.unit_tree.delete(*self.unit_tree.get_children())
        keys = self.queue_keys()
        quality={key for issue in self.session.quality_issues() for key in issue['unit_ids']}
        for i,key in enumerate(keys):
            unit = self.session.unit(key)
            done = self.session.state['labels']['A'].get(key,{}).get('task_inventory_complete')
            self.unit_tree.insert('', 'end', iid=key, text=f'{i+1}. {unit["source_locations"]}', values=('QC' if key in quality else 'Đã rà' if done else 'Chờ',))
        target = previous if keep and previous in keys else (keys[0] if keys else None)
        if target:
            self.unit_tree.selection_set(target); self.unit_tree.see(target)
        self.loading = False
        if target:self.load_unit(target)
        else:
            self.current_unit = None
            self.task_tree.delete(*self.task_tree.get_children())

    def load_unit(self, key):
        super().load_unit(key)
        self.doc_combo.current(self.doc_ids.index(self.session.unit(key)['document_id']))
        tasks = self.session.tasks(key)
        task = next((t for t in tasks if not self.session.field_done(t) or not self.session.route_done(t)), tasks[0] if tasks else None)
        if task:self.populate_task(task)
        if hasattr(self, 'review_checked'):
            self.reason.set(self.default_reason);self.review_checked.set(False)

    def refresh_tasks(self):
        super().refresh_tasks()
        quality={key for issue in self.session.quality_issues() for key in issue['task_ids']}
        for task in self.session.tasks(self.current_unit):
            status = 'QC' if task['task_id'] in quality else 'Đã chốt' if self.session.field_done(task) and self.session.route_done(task) else 'Cần phòng' if self.session.field_done(task) else 'Cần rà'
            self.task_tree.item(task['task_id'], values=(status,))

    def populate_task(self, task):
        super().populate_task(task)
        if not hasattr(self, 'review_checked'):
            return
        self.loading = True
        review = self.session.state['routing_reviews'].get(task['task_id'], {})
        self.as_of.set(review.get('routing_as_of',self.preferred_as_of))
        self.mode.set(review.get('mode','outside_scope' if task['fields']['commune_relevance']=='0' else 'assigned'))
        self.unit_choice.set(self.unit_names.get(review.get('gold_unit',''),''))
        for key,var in self.cooperating.items():var.set(key in review.get('cooperating_units',[]))
        self.basis.delete('1.0','end');self.basis.insert('1.0',review.get('evidence_unit',''))
        self.basis.edit_modified(False)
        self.loading = False
        self.review_checked.set(False)
        self.show_suggestion(prefill=not review)
        self.routing_dirty=False

    def show_suggestion(self, prefill=False):
        if not self.current_unit or not hasattr(self,'suggestion_text'):
            return
        try:
            result = routing.route({'fields':{f:self.get_field(f) for f in core.human.FIELDS}},
                                  self.session.config,self.session.config_hash,self.as_of.get().strip())
            self.suggestion_text.configure(state='normal');self.suggestion_text.delete('1.0','end')
            for candidate in result['candidates']:
                self.suggestion_text.insert('end', f'{candidate["unit_id"]} — {candidate["unit_name"]}\n'
                    f'Khớp: {", ".join(candidate["matched_keywords"])}\n{candidate["authority_source"]}\n\n')
            for note in result['review_triggers']:
                self.suggestion_text.insert('end','PHỐI HỢP: '+note['review_note']+'\n\n')
            for excluded in result['excluded_candidates']:
                self.suggestion_text.insert('end','LOẠI TRỪ '+excluded['unit_id']+': '+excluded['source_basis']+'\n\n')
            self.suggestion_text.configure(state='disabled')
            if prefill and result['proposed_unit'] and self.mode.get()=='assigned':
                self.unit_choice.set(self.unit_names[result['proposed_unit']])
        except (ValueError, KeyError) as exc:
            self.error(exc)

    def open_unit_source(self):
        key = self.selected_unit()
        if key:
            self.run(lambda:os.startfile(self.session.root / next(u['source_file'] for u in self.session.config['units'] if u['unit_id']==key)))

    def finish_unit(self):
        if not self.current_unit:return
        mode=self.mode.get()
        if mode=='abstain' and self.reason.get().strip()==self.default_reason:
            self.error('Ghi rõ vì sao chưa đủ căn cứ chọn phòng trong ô lý do.');return
        key=self.selected_unit() if mode=='assigned' else ''
        cooperating=[k for k,v in self.cooperating.items() if v.get()] if mode=='assigned' else []
        ok,task_id=self.run(lambda:self.session.review_and_route(self.current_unit,
            {f:self.get_field(f) for f in core.human.FIELDS},self.anchors,self.reviewer_id(),self.reason.get(),
            self.task_id,self.selected_evidence,checked=self.review_checked.get(),mode=mode,unit=key,
            cooperating=cooperating,as_of=self.as_of.get().strip(),evidence_unit=self.basis.get('1.0','end').strip(),inventory_complete=True))
        if ok:
            self.task_dirty=False;self.routing_dirty=False;self.task_id=task_id;self.next_unit()

    def no_task(self):
        if self.current_unit:
            if self.run(lambda:self.session.finish_units([self.current_unit],self.reviewer_id(),self.reason.get(),
                                                         no_tasks=True,source_checked=self.review_checked.get()))[0]:
                self.task_dirty=False;self.routing_dirty=False;self.next_unit()

    def next_unit(self):
        if not self.before_switch():return
        pending = [t for t in self.session.tasks() if not self.session.field_done(t) or not self.session.route_done(t)]
        if self.queue_document:
            pending = [t for t in pending if t['document_id']==self.queue_document]
        if pending:
            task=pending[0];self.current_unit=task['unit_id'];self.refresh_units(keep=True)
            return
        self.refresh_units(keep=True)
        self.messagebox.showinfo('Hết task còn chờ', 'Đã rà các task trong hàng đợi. Chốt danh mục các đoạn còn chờ, rà đủ PDF khi cần E5, rồi xuất/khóa gold.')

    def merge_document_tasks(self):
        if not self.current_unit or not self.before_switch():return
        doc=self.session.unit(self.current_unit)['document_id']
        tasks=[t for t in self.session.tasks() if t['document_id']==doc]
        dialog=self.tk.Toplevel(self.root);dialog.title('Ghép task cùng văn bản');dialog.geometry('900x500')
        self.ttk.Label(dialog,text='Chọn các task thực sự nối cùng một nhiệm vụ. Giữ ID cha và mapping; bản con cần rà lại trường/phòng.',wraplength=850).pack(fill='x',padx=8,pady=8)
        box=self.tk.Listbox(dialog,selectmode='extended',exportselection=False,width=110)
        box.pack(fill='both',expand=True,padx=8)
        for task in tasks:box.insert('end',self.session.unit(task['unit_id'])['source_locations']+' | '+task['fields']['task_text'][:150])
        def accept():
            ids=[tasks[i]['task_id'] for i in box.curselection()]
            ok,key=self.run(lambda:self.session.merge_across_units(ids,self.reviewer_id(),self.reason.get()))
            if ok:
                dialog.destroy();task=next(t for t in self.session.tasks() if t['task_id']==key)
                self.current_unit=task['unit_id'];self.refresh_units(keep=True)
        self.ttk.Button(dialog,text='Ghép các task chọn — tạo bản con cần review',command=accept).pack(pady=8)

    def export(self):
        if self.before_switch():
            ok,path=self.run(self.session.export)
            if ok:self.messagebox.showinfo('Đã xuất draft',str(path)+'\nChưa approved khi còn mục chờ.')

    def consolidate_duplicates(self):
        if not self.before_switch():return
        groups=self.session.duplicate_groups()
        if not groups:
            self.messagebox.showinfo('Không có bản trùng','Không có task trùng toàn bộ trường và span.');return
        if self.messagebox.askyesno('Gộp bản trùng hoàn toàn',f'Có {len(groups)} nhóm trùng. Chỉ gộp khi các quyết định phòng cũng giống nhau. Giữ ID đầu làm chuẩn, giữ bản kia dưới dạng alias và có mapping/audit; không xóa nguồn. Đồng ý?'):
            ok,_=self.run(lambda:self.session.consolidate_exact_duplicates(self.reviewer_id(),
                'Người duyệt xác nhận gộp bản trùng toàn bộ trường/span và cùng quyết định phòng; giữ canonical ID và alias.'))
            if ok:self.refresh_units()

    def fill_qc_proposals(self):
        if not self.task_id:return
        try:
            proposal=self.session.qc_field_proposals(self.task_id)
            if not proposal['changes']:
                self.messagebox.showinfo('Không có đề xuất trường','Task này không có gợi ý sửa trường QC tự động.');return
            for field,value in proposal['changes'].items():self.set_field(field,value)
            self.selected_evidence.update(proposal['evidence'])
            self.task_dirty=True;self.review_checked.set(False)
            self.show_suggestion()
        except (ValueError,KeyError) as exc:self.error(exc)

    def freeze(self):
        if not self.before_switch():return
        if self.session.quality_issues():
            self.queue_mode='quality';self.queue_document=None;self.refresh_units()
            self.messagebox.showerror('Còn mục QC','Còn task trùng hoặc trường cần kiểm tra nguồn. Đã mở hàng đợi Chỉ các mục QC; xử lý trước khi khóa gold.');return
        if self.messagebox.askyesno('Khóa gold task và phòng', 'Xác nhận đã rà mọi task/trường/phòng trong phiên và nghiệm thu phiên bản riêng? Không thay gold đoạn. Độ phủ E5 chỉ đủ khi đã xác nhận PDF.'):
            ok,path=self.run(lambda:self.session.export(True,self.reviewer_id(),self.reason.get()))
            if ok:self.messagebox.showinfo('Đã khóa phiên bản',str(path)+'\nGold E3/E4 riêng. Xem manifest về độ phủ E5.')


def main():
    for stream in [sys.stdout,sys.stderr]:
        if hasattr(stream,'reconfigure'):stream.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch',type=Path,default=core.human.DEFAULT_BATCH)
    parser.add_argument('--reviewer-id',default='')
    parser.add_argument('--routing-as-of',default='2026-12-15',help='Ngày cấu hình phân luồng mặc định, người review có thể sửa.')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true');mode.add_argument('--prepare',action='store_true')
    args=parser.parse_args();path=args.batch/core.human.DIRECTORY/core.FOLDER
    if args.check and not path.exists():
        print(json.dumps(dict(created=False,source_packet=str(args.batch/core.human.DIRECTORY/core.PACKET)),indent=2));return
    path=core.initialize(args.batch,routing_as_of=args.routing_as_of);session=core.Session(path)
    if args.check or args.prepare:
        print(json.dumps(dict(path=str(path),**session.progress()),ensure_ascii=False,indent=2));return
    session.open()
    try:
        import tkinter as tk
        root=tk.Tk();TaskGoldWorkbench(root,session,args.reviewer_id);root.mainloop()
    finally:session.close()


if __name__=='__main__':main()
