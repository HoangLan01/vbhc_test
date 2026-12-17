"""Desktop rà/sửa/giữ/loại ngoại lệ E5; quyết định lưu riêng, không ghi gold cũ."""
import argparse
import json
import sys
import os
from pathlib import Path

import e5_coverage_review_core as core
from review_training_supplement import Workbench as SourceEditor, LABELS, DEFAULT_REASON


def configure_display():
    """Dùng tọa độ màn hình thật trên Windows có scale125/150%."""
    if os.name=='nt':
        import ctypes
        try:ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError,OSError):pass


class Workbench(SourceEditor):
    def __init__(self,root,session,reviewer=''):
        super().__init__(root,session,reviewer)
        root.title('Đối soát độ phủ E5 — sửa, giữ/loại và lưu quyết định')
        for widget in root.winfo_children():
            if isinstance(widget,self.ttk.Label) and 'mẫu TRAIN mới' in widget.cget('text'):
                widget.configure(text=f'{len(self.ids)} ngoại lệ mới; giữ nguyên {len(session.inherited)} task cũ. '
                    'F5: giữ & tiếp | F8: loại & tiếp | Ctrl+S: lưu. Chưa ghi vào gold.')
        for widget in self.tree.master.winfo_children():
            if isinstance(widget,self.ttk.Button) and 'HTML' in widget.cget('text'):widget.pack_forget()
        self.finish_button.configure(text='Xuất quyết định đã rà',command=self.export)
        self.export_button.configure(text='Xuất bản tiến độ hiện tại',command=self.export)
        self.pdf.session.reserved=set(session.documents)
        self.pdf.session.partition={k:dict(preparation_role='research_holdout') for k in session.documents}
        segment_order={key:i for i,key in enumerate(session.segments)}
        self.ids.sort(key=lambda k:(session.rows[k]['group'],session.rows[k]['source_file'],
            segment_order[session.rows[k]['evidence']['source_text'][0]['segment_id']],
            session.rows[k]['evidence']['source_text'][0]['start'],k))
        nav=self.tree.master
        self.group=self.tk.StringVar(value='Tất cả nhóm')
        self._selected_group='Tất cả nhóm'
        chooser=self.ttk.Combobox(nav,textvariable=self.group,state='readonly',
            values=['Tất cả nhóm']+sorted({r['group'] for r in session.rows.values()}),width=30)
        chooser.pack(before=self.tree,fill='x',pady=3)
        chooser.bind('<<ComboboxSelected>>',self.change_group)
        body=next(w for w in root.winfo_children() if isinstance(w,self.ttk.Panedwindow))
        scope_bar=self.ttk.Frame(root,padding=(10,4));scope_bar.pack(before=body,fill='x')
        self.ttk.Label(scope_bar,text='Phạm vi task đang xem:').pack(side='left')
        self.scope=self.tk.StringVar();self.scope_box=self.ttk.Combobox(scope_bar,textvariable=self.scope,
            state='readonly',values=['Chưa chốt','1 — Thuộc trách nhiệm cấp xã','0 — Ngoài trách nhiệm cấp xã'],width=32)
        self.scope_box.pack(side='left',padx=5)
        self.ttk.Label(scope_bar,text='Giữ task cần chọn 0/1. Loại đề xuất không buộc điền field.').pack(side='left')
        editor=self.widgets['source_text'].master
        route_panel=self.ttk.LabelFrame(editor,text='Phòng xử lý — áp dụng 15/12/2026 (có thể để chờ)',padding=6)
        route_panel.pack(before=editor.winfo_children()[0],fill='x',pady=4)
        self.unit_options={'Chưa chốt phòng':'','Từ chối gợi ý / thiếu căn cứ':'__ABSTAIN__'}
        self.unit_options.update({u['unit_name']:k for k,u in session.catalog.items()})
        self.route=self.tk.StringVar();self.route_checked=self.tk.BooleanVar(value=False)
        self.ttk.Combobox(route_panel,textvariable=self.route,values=list(self.unit_options),state='readonly',width=38).pack(fill='x')
        self.route_evidence=self.tk.StringVar()
        self.ttk.Label(route_panel,textvariable=self.route_evidence,wraplength=410).pack(fill='x')
        self.ttk.Checkbutton(route_panel,text='Đã đối chiếu căn cứ phòng nếu chọn giao phòng',variable=self.route_checked).pack(anchor='w')
        self.scope.trace_add('write',self.scope_changed)
        self.route.trace_add('write',self.route_changed)
        self.route_checked.trace_add('write',self.mark_dirty)
        self.refresh_list()
        pending=[k for k in self.ids if k not in session.state['reviews']]
        key=session.state.get('last_task_id')
        self.show(key if key in pending else pending[0] if pending else self.ids[-1])

    def visible_ids(self):
        group=self.group.get() if hasattr(self,'group') else 'Tất cả nhóm'
        return [k for k in self.ids if (group=='Tất cả nhóm' or self.session.rows[k]['group']==group)
            and (not self.only_pending.get() or k not in self.session.state['reviews'])]

    def refresh_list(self):
        self.loading=True;self.tree.delete(*self.tree.get_children())
        for key in self.visible_ids():
            saved=self.session.state['reviews'].get(key)
            status='Đã giữ' if saved and saved['edit']['action']=='keep' else 'Đã loại' if saved else 'Chờ'
            self.tree.insert('','end',iid=key,text=self.session.rows[key]['title'],values=(status,))
        if self.current and self.tree.exists(self.current):self.tree.selection_set(self.current)
        progress=self.session.progress()
        self.status.set(f'Đã rà {progress["reviewed"]}/{progress["tasks"]} | Giữ {progress["kept"]} | '
                        f'Loại {progress["excluded"]} | Chờ phòng {progress["routing_pending"]}')
        self.finish_button.configure(state='normal' if not progress['pending'] else 'disabled')
        self.export_button.configure(state='normal' if progress['reviewed'] else 'disabled')
        self.loading=False

    def show(self,key):
        super().show(key)
        proposal=self.session.rows[key]
        self.location.set(proposal['title']+'\n'+proposal['group']+' — '+proposal['rationale']+'\n'+self.location.get())
        if hasattr(self,'scope'):
            self.loading=True;row=self.session.row(key)
            self.scope.set({'0':'0 — Ngoài trách nhiệm cấp xã','1':'1 — Thuộc trách nhiệm cấp xã'}.get(row['fields']['commune_relevance'],'Chưa chốt'))
            route=row['routing'];unit=route.get('gold_unit','')
            self.route.set(next((name for name,value in self.unit_options.items() if value==unit),'Chưa chốt phòng')
                if route['mode']!='abstain' else 'Từ chối gợi ý / thiếu căn cứ')
            self.route_checked.set(bool(route.get('checked')));self.render_authority()
            self.loading=False;self.dirty=False

    def render_authority(self):
        key=self.unit_options.get(self.route.get(),'')
        unit=self.session.catalog.get(key)
        self.route_evidence.set((unit['authority_source']+'\n'+unit.get('description','')) if unit else
            'Chỉ xác nhận trường cũng lưu được; để phòng chờ nếu chưa đủ căn cứ. Không suy phòng từ chủ thể trong nguồn.')

    def scope_changed(self,*args):
        if not self.loading:self.mark_dirty()

    def route_changed(self,*args):
        if not self.loading:self.route_checked.set(False);self.mark_dirty()
        self.render_authority()

    def change_group(self,event=None):
        if not self.before_switch():self.group.set(self._selected_group);return
        self._selected_group=self.group.get()
        self.refresh_list()
        if self.visible_ids():self.show(self.visible_ids()[0])

    def save(self,advance=False):
        try:
            values={k:self.get(k) for k in LABELS}
            choice=self.scope.get()[:1]
            values['commune_relevance']=choice if choice in {'0','1'} else ''
            previous=self.session.row(self.current)['fields']
            if values['deadline_raw']!=previous['deadline_raw']:
                kind,iso=core.packet.fields.normalize_deadline(values['deadline_raw'])
                if values['deadline_iso']==previous['deadline_iso']:values['deadline_iso']=iso;self.put('deadline_iso',iso)
                if values['deadline_type']==previous['deadline_type']:values['deadline_type']=kind;self.put('deadline_type',kind)
            selected=self.unit_options[self.route.get()]
            mode='outside_scope' if values['commune_relevance']=='0' else 'abstain' if selected=='__ABSTAIN__' else 'assigned' if selected else 'pending'
            routing=dict(mode=mode,gold_unit=selected if mode=='assigned' else '',checked=self.route_checked.get(),
                routing_as_of='2026-12-15')
            edit=self.session.make_edit(self.current,values,self.chosen,self.role_refs,self.action.get(),self.normalized.get(),routing)
            self.session.save(edit,self.reviewer.get(),self.reason.get(),self.checked.get())
            self.dirty=False;key=self.current;self.refresh_list()
            if advance:
                start=self.ids.index(key)+1
                pending=[k for k in self.ids[start:]+self.ids[:start] if k in self.visible_ids() and k not in self.session.state['reviews']]
                if pending:self.show(pending[0])
                elif self.session.progress()['pending']==0:self.messagebox.showinfo('Đã rà đủ','Đã lưu đủ các ngoại lệ. Có thể xuất quyết định; gold cũ chưa bị thay đổi.')
                else:self.messagebox.showinfo('Hết nhóm đang lọc','Nhóm này đã rà xong. Đổi bộ lọc để xem nhóm còn chờ.')
            else:self.show(key)
            return True
        except core.FieldSourceError as exc:
            if exc.field in LABELS:self.destination.set(LABELS[exc.field]);self.widgets[exc.field].focus_set()
            self.messagebox.showerror('Cần chọn đúng chữ nguồn',str(exc));return False
        except (ValueError,OSError) as exc:
            self.messagebox.showerror('Chưa lưu',str(exc));return False

    def navigate(self,delta):
        if self.before_switch():
            ids=self.visible_ids()
            if ids:self.show(ids[((ids.index(self.current) if self.current in ids else 0)+delta)%len(ids)])

    def export(self):
        if not self.before_switch():return
        try:self.messagebox.showinfo('Đã xuất quyết định',str(self.session.export())+'\nChưa ghép hoặc ghi đè gold cũ.')
        except (ValueError,OSError) as exc:self.messagebox.showerror('Chưa xuất',str(exc))

    def finish(self):self.export()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet',type=Path,default=core.DEFAULT_PACKET)
    parser.add_argument('--spec',type=Path,default=core.DEFAULT_SPEC)
    parser.add_argument('--reviewer-id',default='');parser.add_argument('--check',action='store_true')
    args=parser.parse_args();session=core.Session(args.packet,args.spec)
    if args.check:print(json.dumps(session.progress(),ensure_ascii=True));return
    session.open()
    try:
        import tkinter as tk
        configure_display()
        root=tk.Tk();root.withdraw();Workbench(root,session,args.reviewer_id);root.deiconify();root.mainloop()
    finally:session.close()


if __name__=='__main__':
    try:main()
    except (ValueError,OSError) as exc:
        if Path(sys.executable).name.lower()=='pythonw.exe':
            import tkinter as tk
            from tkinter import messagebox
            error=tk.Tk();error.withdraw();messagebox.showerror('Chưa mở được tool E5',str(exc));error.destroy()
        raise SystemExit(str(exc))
