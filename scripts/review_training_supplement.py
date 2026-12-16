"""Tool desktop đơn giản để rà/sửa lô TRAIN bổ sung và ghép nhãn khi đã chốt đủ."""
import argparse
import copy
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import supplement_review_core as core

DEFAULT_REASON='Đã đối chiếu nguồn, liên kết trường và các trường không được nêu của nhiệm vụ.'
LABELS=dict(source_text='Quote nguồn của nhiệm vụ',task_text='Nội dung nhiệm vụ',source_actor='Chủ thể được nêu trong nguồn',
            actor_role='Vai trò',deadline_raw='Thời hạn nguyên văn',deadline_iso='Ngày ISO',deadline_type='Loại thời hạn',deliverable='Sản phẩm')


class Workbench:
    def __init__(self,root,session,reviewer=''):
        import tkinter as tk
        from tkinter import ttk,messagebox,filedialog
        from tkinter.scrolledtext import ScrolledText
        from review_near_duplicates import SourcePanel
        self.tk,self.ttk,self.messagebox,self.filedialog=tk,ttk,messagebox,filedialog
        self.root,self.session=root,session
        self.current=None;self.loading=False;self.dirty=False;self.chosen={};self.role_refs=[]
        self.ids=sorted(session.rows,key=lambda key:(session.documents[session.rows[key]['document_id']]['filename'],
            session.rows[key]['evidence']['source_text'][0]['segment_id'],key))
        root.title('TRAIN bổ sung — rà và sửa các mẫu mới')
        root.geometry(f'{min(1520,root.winfo_screenwidth()-60)}x{min(940,root.winfo_screenheight()-90)}')
        root.minsize(1040,660)
        ttk.Style().configure('TLabel',font=('Segoe UI',10));ttk.Style().configure('TButton',font=('Segoe UI',10))
        header=ttk.Frame(root,padding=8);header.pack(fill='x')
        self.status=tk.StringVar();ttk.Label(header,textvariable=self.status,font=('Segoe UI',12,'bold')).pack(side='left')
        ttk.Label(header,text='Mã người duyệt:').pack(side='left',padx=(15,5))
        self.reviewer=tk.StringVar(value=reviewer or session.state.get('preferred_reviewer',''))
        ttk.Entry(header,textvariable=self.reviewer,width=16).pack(side='left')
        self.finish_button=ttk.Button(header,text='Chốt & ghép bộ nhãn',command=self.finish);self.finish_button.pack(side='right')
        ttk.Label(root,text=f'Chỉ {len(self.ids)} mẫu TRAIN mới • Tái dùng {len(session.inherited)} nhãn cũ • DEV giữ nguyên.  '
            'F5: đã rà & giữ tiếp | F8: loại & tiếp | Ctrl+S: lưu | Ctrl+Enter: lưu & tiếp',padding=(10,2)).pack(fill='x')
        body=ttk.Panedwindow(root,orient='horizontal');body.pack(fill='both',expand=True,padx=8,pady=5)
        nav=ttk.Frame(body,width=255);middle=ttk.Frame(body);right=ttk.Frame(body,width=460)
        body.add(nav,weight=0);body.add(middle,weight=3);body.add(right,weight=2)
        self.only_pending=tk.BooleanVar(value=False)
        ttk.Checkbutton(nav,text='Chỉ các mẫu còn chờ',variable=self.only_pending,command=self.refresh_list).pack(anchor='w')
        self.tree=ttk.Treeview(nav,columns=('status',),show='tree headings',selectmode='browse')
        self.tree.heading('#0',text='Mẫu / văn bản');self.tree.column('#0',width=200,minwidth=130)
        self.tree.heading('status',text='Trạng thái');self.tree.column('status',width=66,minwidth=60)
        self.tree.pack(fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',self.select_task)
        ttk.Button(nav,text='Nhập bản sửa HTML (nháp)',command=self.import_edits).pack(fill='x',pady=(6,2))
        self.export_button=ttk.Button(nav,text='Xuất bản đã rà',command=self.export);self.export_button.pack(fill='x')
        self.location=tk.StringVar();ttk.Label(middle,textvariable=self.location,wraplength=650).pack(fill='x')
        self.tabs=ttk.Notebook(middle);self.tabs.pack(fill='both',expand=True)
        text_tab=ttk.Frame(self.tabs);pdf_tab=ttk.Frame(self.tabs)
        self.tabs.add(text_tab,text='NGUỒN CHỮ — bôi chọn để điền');self.tabs.add(pdf_tab,text='PDF / bản gốc')
        self.raw_text=ScrolledText(text_tab,wrap='word',font=('Segoe UI',11),exportselection=False)
        self.raw_text.pack(fill='both',expand=True)
        self.raw_text.tag_configure('focus_quote',background='#fff1bb')
        self.raw_text.tag_configure('field_span',background='#d6ebff')
        self.raw_text.configure(state='disabled')
        adapter=SimpleNamespace(documents=session.documents,metadata={},reserved=set(),exposure_aliases={},
            partition={k:dict(preparation_role='legacy_train') for k in session.documents},source=session.source)
        self.pdf=SourcePanel(pdf_tab,adapter,'Bản gốc');self.pdf.frame.pack(fill='both',expand=True)
        self.pdf_task=None;self.tabs.bind('<<NotebookTabChanged>>',self.show_pdf)
        chooser=ttk.Frame(text_tab,padding=(0,5));chooser.pack(fill='x')
        ttk.Label(chooser,text='Điền vào:').pack(side='left')
        self.destination=tk.StringVar(value=LABELS['source_actor'])
        ttk.Combobox(chooser,textvariable=self.destination,state='readonly',
            values=[LABELS[k] for k in ['source_text','task_text','source_actor','actor_role','deadline_raw','deliverable']],width=27).pack(side='left',padx=4)
        ttk.Button(chooser,text='Chọn nguồn → Điền',command=self.copy_selection).pack(side='left')
        ttk.Button(chooser,text='Xóa trường',command=self.clear_chosen).pack(side='left',padx=4)
        canvas=tk.Canvas(right,highlightthickness=0);scroll=ttk.Scrollbar(right,orient='vertical',command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set);canvas.pack(side='left',fill='both',expand=True);scroll.pack(side='right',fill='y')
        editor=ttk.Frame(canvas,padding=7);editor_id=canvas.create_window((0,0),window=editor,anchor='nw')
        editor.bind('<Configure>',lambda event:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda event:canvas.itemconfigure(editor_id,width=event.width))
        ttk.Label(editor,text='Các ô đã điền là đề xuất. Rà cả trường trống.',wraplength=440).pack(fill='x')
        self.widgets={};self.variables={}
        for field,label in LABELS.items():
            ttk.Label(editor,text=label).pack(anchor='w',pady=(6,1))
            if field in {'actor_role','deadline_type','deadline_iso'}:
                variable=tk.StringVar();self.variables[field]=variable
                if field=='deadline_iso':widget=ttk.Entry(editor,textvariable=variable)
                else:widget=ttk.Combobox(editor,textvariable=variable,state='readonly',values=core.packet.rules.ROLES if field=='actor_role' else core.packet.rules.TYPES)
                variable.trace_add('write',self.mark_dirty)
            else:
                widget=tk.Text(editor,height=3 if field in {'source_text','task_text'} else 2,wrap='word',font=('Segoe UI',10),undo=True)
                widget.bind('<<Modified>>',self.text_changed)
            widget.pack(fill='x');widget.bind('<FocusIn>',lambda event,k=field:self.highlight_field(k));self.widgets[field]=widget
        self.normalized=tk.BooleanVar(value=False)
        ttk.Checkbutton(editor,text='Nội dung là diễn đạt lại, không gắn span nguyên văn',variable=self.normalized,command=self.mark_dirty).pack(anchor='w',pady=5)
        self.action=tk.StringVar(value='keep')
        action_row=ttk.Frame(editor);action_row.pack(fill='x',pady=4)
        for text,value in [('Giữ task','keep'),('Loại task','exclude')]:
            ttk.Radiobutton(action_row,text=text,variable=self.action,value=value,command=self.mark_dirty).pack(side='left',padx=(0,12))
        ttk.Label(editor,text='Lý do / ghi chú:').pack(anchor='w')
        self.reason=tk.StringVar(value=DEFAULT_REASON);ttk.Entry(editor,textvariable=self.reason).pack(fill='x')
        self.reason.trace_add('write',self.mark_dirty)
        self.checked=tk.BooleanVar(value=False)
        ttk.Checkbutton(editor,text='Đã rà nguồn, liên kết trường và trường không nêu',variable=self.checked).pack(anchor='w',pady=8)
        footer=ttk.Frame(root,padding=8);footer.pack(fill='x')
        ttk.Button(footer,text='← Trước',command=lambda:self.navigate(-1)).pack(side='left')
        ttk.Button(footer,text='Để sau / Tiếp →',command=lambda:self.navigate(1)).pack(side='left',padx=5)
        ttk.Button(footer,text='Lưu (Ctrl+S)',command=lambda:self.save(False)).pack(side='right')
        ttk.Button(footer,text='LƯU & TIẾP (Ctrl+Enter)',command=lambda:self.save(True)).pack(side='right',padx=6)
        ttk.Button(footer,text='F5 — Đã rà, giữ & tiếp',command=self.quick_keep).pack(side='right')
        root.bind('<Control-s>',lambda event:self.save(False));root.bind('<Control-Return>',lambda event:self.save(True))
        root.bind('<F5>',lambda event:self.quick_keep());root.bind('<F8>',lambda event:self.quick_exclude())
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.refresh_list()
        pending=[key for key in self.ids if key not in session.state['reviews']]
        resume=session.state.get('last_task_id')
        self.show(resume if resume in pending else pending[0] if pending else self.ids[-1])

    def get(self,field):
        return self.variables[field].get() if field in self.variables else self.widgets[field].get('1.0','end-1c')

    def put(self,field,value):
        if field in self.variables:self.variables[field].set(value)
        else:
            widget=self.widgets[field];widget.delete('1.0','end');widget.insert('1.0',value);widget.edit_modified(False)

    def mark_dirty(self,*args):
        if not self.loading:self.dirty=True;self.checked.set(False)

    def text_changed(self,event):
        if event.widget.edit_modified():self.mark_dirty();event.widget.edit_modified(False)

    def refresh_list(self):
        self.loading=True;self.tree.delete(*self.tree.get_children())
        for index,key in enumerate(self.ids,1):
            saved=self.session.state['reviews'].get(key)
            if self.only_pending.get() and saved:continue
            row=self.session.rows[key];name=Path(self.session.documents[row['document_id']]['filename']).name
            status='Đã loại' if saved and saved['edit']['action']=='exclude' else 'Đã giữ' if saved else 'Chờ'
            self.tree.insert('', 'end',iid=key,text=f'{index}. {name}',values=(status,))
        if self.current and self.tree.exists(self.current):self.tree.selection_set(self.current);self.tree.see(self.current)
        self.loading=False
        p=self.session.progress();approved=(self.session.folder/'approved_fields_v1/approval_manifest.json').exists()
        self.status.set(f'Đã rà {p["reviewed"]}/{p["tasks"]} | Giữ {p["kept"]} | Loại {p["excluded"]}'+(' | ĐÃ GHÉP NHÃN' if approved else ''))
        self.finish_button.configure(state='normal' if not p['pending'] and not approved else 'disabled')
        self.export_button.configure(state='normal' if not p['pending'] else 'disabled')

    def tk_position(self,offset):
        prefix=self.session.row(self.current)['context_text'][:offset]
        count=int(self.root.tk.call('string','length',prefix))
        return f'1.0+{count}c'

    def show(self,key):
        self.loading=True;self.current=key
        row=self.session.row(key);self.chosen=copy.deepcopy(row['evidence']);self.role_refs=copy.deepcopy(row.get('role_evidence',[]))
        for field in LABELS:self.put(field,row['fields'].get(field,''))
        self.action.set(row['action']);self.normalized.set(row.get('human_normalized_task_text',False))
        saved=self.session.state['reviews'].get(key)
        self.reason.set(saved['rationale'] if saved else DEFAULT_REASON);self.checked.set(bool(saved))
        self.raw_text.configure(state='normal');self.raw_text.delete('1.0','end');self.raw_text.insert('1.0',row['context_text']);self.raw_text.configure(state='disabled')
        self.raw_text.tag_remove('focus_quote','1.0','end')
        for a,b in core.packet.context_spans(row['evidence']['source_text'],row['context_refs']):
            self.raw_text.tag_add('focus_quote',self.tk_position(a),self.tk_position(b));self.raw_text.see(self.tk_position(a))
        self.location.set(Path(self.session.documents[row['document_id']]['filename']).name+'\n'+
            '; '.join(dict.fromkeys(r['source_location'] for r in row['evidence']['source_text'])))
        if self.tree.exists(key):self.tree.selection_set(key);self.tree.see(key)
        self.loading=False;self.dirty=False;self.show_pdf()

    def highlight_field(self,field):
        if not self.current:return
        row=self.session.row(self.current)
        refs=self.role_refs if field=='actor_role' else self.chosen.get(field,[])
        self.raw_text.tag_remove('field_span','1.0','end')
        for a,b in core.packet.context_spans(refs,row['context_refs']):
            self.raw_text.tag_add('field_span',self.tk_position(a),self.tk_position(b))

    def show_pdf(self,event=None):
        if not self.current or self.tabs.index(self.tabs.select())!=1 or self.pdf_task==self.current:return
        row=self.session.row(self.current);self.pdf.show(row['document_id'])
        match=re.search(r'page:(\d+)',row['evidence']['source_text'][0]['source_location'])
        if match:self.pdf.page=int(match[1])-1;self.pdf.render()
        self.pdf_task=self.current

    def copy_selection(self):
        try:
            first,last=self.raw_text.index('sel.first'),self.raw_text.index('sel.last')
            start=len(self.raw_text.get('1.0',first));end=len(self.raw_text.get('1.0',last))
            value,refs=self.session.selection(self.current,start,end)
            field=next(k for k,v in LABELS.items() if v==self.destination.get())
            if field=='actor_role':value=value.lower();self.role_refs=refs
            else:self.chosen[field]=refs
            self.put(field,value)
            if field=='deadline_raw':
                kind,iso=core.packet.rules.normalize_deadline(value);self.put('deadline_type',kind);self.put('deadline_iso',iso)
            self.mark_dirty();self.highlight_field(field)
        except (self.tk.TclError,ValueError) as exc:self.messagebox.showerror('Chọn nguồn',str(exc))

    def clear_chosen(self):
        field=next(k for k,v in LABELS.items() if v==self.destination.get())
        self.put(field,'')
        if field=='actor_role':self.role_refs=[]
        else:self.chosen[field]=[]
        if field=='deadline_raw':self.put('deadline_iso','');self.put('deadline_type','')
        self.mark_dirty()

    def save(self,advance=False):
        try:
            fields=dict(self.session.row(self.current)['fields'])
            fields.update({field:self.get(field) for field in LABELS})
            previous=self.session.row(self.current)['fields']
            if fields['deadline_raw']!=previous['deadline_raw']:
                kind,iso=core.packet.rules.normalize_deadline(fields['deadline_raw'])
                if fields['deadline_iso']==previous['deadline_iso']:fields['deadline_iso']=iso
                if fields['deadline_type']==previous['deadline_type']:fields['deadline_type']=kind
            edit=self.session.make_edit(self.current,fields,self.chosen,self.role_refs,self.action.get(),self.normalized.get())
            self.root.configure(cursor='watch');self.root.update_idletasks()
            self.session.save(edit,self.reviewer.get(),self.reason.get(),self.checked.get())
            self.dirty=False;self.refresh_list()
            if advance:
                start=self.ids.index(self.current)+1
                choices=[key for key in self.ids[start:]+self.ids[:start] if key not in self.session.state['reviews']]
                if choices:self.show(choices[0])
                else:self.messagebox.showinfo('Đã rà đủ','Đã chốt hết mẫu mới. Có thể bấm Chốt & ghép bộ nhãn.')
            else:self.show(self.current)
            return True
        except core.FieldSourceError as exc:
            if exc.field in LABELS:
                self.destination.set(LABELS[exc.field]);self.widgets[exc.field].focus_set()
            self.messagebox.showerror('Cần chọn nguồn cho ô đang sửa',str(exc));return False
        except (ValueError,OSError) as exc:self.messagebox.showerror('Chưa lưu',str(exc));return False
        finally:self.root.configure(cursor='')

    def quick_keep(self):
        self.action.set('keep');self.checked.set(True);self.save(True)

    def quick_exclude(self):
        self.action.set('exclude')
        if self.reason.get()==DEFAULT_REASON:self.reason.set('Đã đối chiếu nguồn; loại đề xuất không phù hợp với một nhiệm vụ độc lập.')
        self.checked.set(True);self.save(True)

    def before_switch(self):
        if not self.dirty:return True
        choice=self.messagebox.askyesnocancel('Có phần sửa chưa lưu','Lưu phần đang sửa trước khi chuyển/đóng?')
        if choice is None:return False
        if choice:return self.save(False)
        self.dirty=False;return True

    def select_task(self,event=None):
        ids=self.tree.selection()
        if self.loading or not ids or ids[0]==self.current:return
        if self.before_switch():self.show(ids[0])
        elif self.current and self.tree.exists(self.current):self.tree.selection_set(self.current)

    def navigate(self,delta):
        if self.before_switch():self.show(self.ids[(self.ids.index(self.current)+delta)%len(self.ids)])

    def import_edits(self):
        if not self.before_switch():return
        path=self.filedialog.askopenfilename(title='Chọn file sửa xuất từ HTML',filetypes=[('JSON','*.json')])
        if not path:return
        try:
            self.session.import_draft(path,self.reviewer.get());self.refresh_list();self.show(self.current)
            self.messagebox.showinfo('Đã nhập bản sửa','Đã giữ các thay đổi ở dạng nháp. Chưa tự đánh dấu người đã rà; dùng F5/Lưu sau khi xem.')
        except (ValueError,OSError) as exc:self.messagebox.showerror('Chưa nhập',str(exc))

    def export(self):
        if not self.before_switch():return
        try:
            path,_=self.session.export();self.messagebox.showinfo('Đã xuất bản đã rà',str(path))
        except (ValueError,OSError) as exc:self.messagebox.showerror('Chưa xuất',str(exc))

    def finish(self):
        if not self.before_switch():return
        p=self.session.progress()
        if p['pending']:self.messagebox.showerror('Còn mẫu chờ','Cần lưu review hết các mẫu mới.');return
        if not self.messagebox.askyesno('Chốt bộ nhãn TRAIN bổ sung',
            f'Giữ {p["kept"]}, loại {p["excluded"]} mẫu mới. Ghép với {p["reused_old"]} nhãn cũ đã được giữ nguyên? Chỉ tạo nhãn, chưa chạy train.'):
            return
        try:
            path=self.session.finish(self.reviewer.get(),'Nghiệm thu sau khi đã rà và lưu từng mẫu TRAIN mới trong tool desktop.')
            self.refresh_list();self.messagebox.showinfo('Đã ghép bộ nhãn',str(path)+'\nLệnh train đúng bản đã sửa nằm trong train_command.txt của thư mục approved này.')
        except (ValueError,OSError) as exc:self.messagebox.showerror('Chưa ghép',str(exc))

    def close(self):
        if self.before_switch():self.session.close();self.root.destroy()


def main():
    for stream in [sys.stdout,sys.stderr]:
        if hasattr(stream,'reconfigure'):stream.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet',type=Path,default=core.DEFAULT_PACKET)
    parser.add_argument('--reviewer-id',default='')
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    if args.check and not (args.packet/core.DIRECTORY).exists():
        _,old,new,_=core.supplement.check(args.packet)
        print(json.dumps(dict(created=False,tasks=len(new),reviewed=0,pending=len(new),reused_old=len(old)),indent=2));return
    core.initialize(args.packet);session=core.Session(args.packet)
    if args.check:print(json.dumps(session.progress(),ensure_ascii=False,indent=2));return
    session.open()
    try:
        import tkinter as tk
        root=tk.Tk();Workbench(root,session,args.reviewer_id);root.mainloop()
    finally:session.close()


if __name__=='__main__':
    try:main()
    except (ValueError,OSError) as exc:
        if Path(sys.executable).name.lower()=='pythonw.exe':
            import tkinter as tk
            from tkinter import messagebox
            error_root=tk.Tk();error_root.withdraw()
            messagebox.showerror('Chưa mở được tool',str(exc),parent=error_root);error_root.destroy()
        raise SystemExit('Chưa mở được tool: '+str(exc))
