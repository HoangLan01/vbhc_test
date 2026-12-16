"""Tool đơn giản chốt metadata lô holdout đã khôi phục, không apply manifest."""
import argparse
import copy
import json
import os
import shutil
import sys
import uuid
from datetime import date,datetime,timezone
from pathlib import Path

import review_manifest_metadata as io

ROOT=Path(__file__).resolve().parents[1]
DEFAULT_INPUT=ROOT/'data/annotations/research_refresh/20261207_074912_493f94d5/holdout_metadata_gui_recovered.csv'
LABELS={'family_id':'Nhóm tài liệu (family)', 'source_url_or_archive':'Nguồn / nơi lưu trữ',
        'permission_basis':'Căn cứ quyền sử dụng','access_level':'Mức truy cập','anonymized':'Ẩn danh', 'doc_type':'Loại văn bản'}


def normalize_date(value):
    value=value.strip()
    if not value:return ''
    try:
        if '/' in value:return datetime.strptime(value,'%d/%m/%Y').date().isoformat()
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise ValueError('Ngày chưa hợp lệ. Nhập DD/MM/YYYY hoặc YYYY-MM-DD, có đủ năm.') from exc


class HoldoutSession:
    def __init__(self,path=DEFAULT_INPUT,root=ROOT):
        self.root=Path(root).resolve();self.path=Path(path).resolve();self.lock=None
        if not self.path.is_relative_to(self.root/'data/annotations/research_refresh'):
            raise ValueError('Chỉ mở biểu holdout trong research_refresh.')
        self.headers,self.rows=io.read_csv_rows(self.path,required=True)
        io.require_columns(self.headers,io.REVIEW_COLUMNS,self.path.name)
        reservation=json.loads((self.root/'data/splits/research_refresh_holdout_reservation.json').read_text(encoding='utf-8'))
        self.reserved={r['document_id']:r for r in reservation['reserved_documents']}
        ids=[r['document_id'] for r in self.rows]
        if len(set(ids))!=len(ids) or set(ids)!=set(self.reserved):
            raise ValueError('Biểu không đúng danh sách văn bản holdout đang giữ riêng.')
        self.expected_hash=io.sha256(self.path)
        for row in self.rows:
            if row['file_sha256']!=self.reserved[row['document_id']]['file_sha256']:
                raise ValueError('Hash identity không khớp reservation.')
            self.source(row)

    def source(self,row):
        path=(self.root/row['filename']).resolve()
        if not path.is_relative_to(self.root) or not path.is_file() or io.sha256(path)!=row['file_sha256']:
            raise ValueError('File nguồn thiếu, nằm ngoài dự án hoặc không khớp SHA-256.')
        return path

    def open(self,force_unlock=False):
        self.lock=io.acquire_lock(self.path,force_unlock)

    def close(self):
        io.release_lock(self.lock);self.lock=None

    def progress(self):
        return dict(total=len(self.rows),approved=sum(r['review_status']=='approved' for r in self.rows),
                    with_date=sum(bool(r['doc_date'].strip()) for r in self.rows),
                    suggestions=sum(bool(r['date_suggestion'].strip()) for r in self.rows))

    def save(self,index,values,approve=False,source_checked=False):
        if self.lock is None or not self.lock.exists():raise ValueError('Chưa khóa phiên ghi biểu.')
        if io.sha256(self.path)!=self.expected_hash:raise ValueError('Biểu đã được sửa ở nơi khác. Đóng và mở lại tool.')
        self.source(self.rows[index])
        if approve and not source_checked:raise ValueError('Cần đánh dấu đã đối chiếu ngày và metadata với bản gốc.')
        rows=copy.deepcopy(self.rows);row=rows[index]
        merged={k:row.get(k,'') for k in [*io.EDITABLE_FIELDS,'reviewer_id','review_notes','review_status']}
        allowed=set(merged)
        if set(values)-allowed:raise ValueError('Không được sửa document_id, filename hoặc hash bằng biểu này.')
        merged.update(values);merged['doc_date']=normalize_date(merged.get('doc_date',''))
        merged['review_status']='approved' if approve else 'needs_review'
        io.apply_form_values(row,merged,approving=approve)
        row['research_status']='RESERVED_HOLDOUT_METADATA_REVIEW_NOT_GOLD'
        # Loại văn bản được giữ nguyên nếu người duyệt không sửa, không đánh rơi metadata khác.
        row['doc_type']=merged.get('doc_type','').strip()
        stamp=datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')+'_'+uuid.uuid4().hex[:6]
        backup=self.path.parent/'metadata_tool_backups'/f'{stamp}.csv';backup.parent.mkdir(exist_ok=True)
        shutil.copy2(self.path,backup)
        if io.sha256(backup)!=self.expected_hash:raise ValueError('Backup không khớp bản đang sửa.')
        audit=self.path.parent/'metadata_tool_audit.jsonl'
        event=dict(utc=datetime.now(timezone.utc).isoformat(),document_id=row['document_id'],
                   reviewer_id=row['reviewer_id'],action='approve_metadata' if approve else 'save_draft',
                   source_checked=bool(source_checked),before_sha256=self.expected_hash,backup=backup.name)
        io.append_audit(audit,dict(event,phase='before_write'))
        io.write_csv_atomic(self.path,self.headers,rows)
        self.rows=rows;self.expected_hash=io.sha256(self.path)
        io.append_audit(audit,dict(event,phase='committed',after_sha256=self.expected_hash))


class MetadataTool:
    def __init__(self,root,session,reviewer=''):
        import tkinter as tk
        from tkinter import ttk,messagebox
        self.tk=tk;self.ttk=ttk;self.messagebox=messagebox;self.root=root;self.session=session
        self.index=next((i for i,r in enumerate(session.rows) if r['review_status']!='approved'),0)
        self.page=0;self.photo=None;self.dirty=False;self.loading=False;self.scale=1.
        root.title('Chốt metadata holdout');root.geometry('1440x880');root.minsize(1050,680)
        ttk.Style().configure('TLabel',font=('Segoe UI',10));ttk.Style().configure('TButton',font=('Segoe UI',10))
        self.status=tk.StringVar();ttk.Label(root,textvariable=self.status,font=('Segoe UI',13,'bold'),padding=12).pack(fill='x')
        panes=ttk.Panedwindow(root,orient='horizontal');panes.pack(fill='both',expand=True,padx=12)
        left=ttk.Frame(panes,width=260);center=ttk.Frame(panes,width=680);right=ttk.Frame(panes,width=420)
        panes.add(left,weight=1);panes.add(center,weight=3);panes.add(right,weight=2)
        self.tree=ttk.Treeview(left,columns=('state',),show='tree headings',selectmode='browse')
        self.tree.heading('#0',text='Văn bản');self.tree.heading('state',text='Trạng thái')
        self.tree.column('#0',width=185);self.tree.column('state',width=80,stretch=False)
        scroll=ttk.Scrollbar(left,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side='left',fill='both',expand=True);scroll.pack(side='right',fill='y')
        for i,row in enumerate(session.rows):self.tree.insert('','end',iid=str(i),text=Path(row['filename']).name[:44],values=('Đã chốt' if row['review_status']=='approved' else 'Chưa chốt',))
        self.tree.bind('<<TreeviewSelect>>',self.select_document)
        self.filename=tk.StringVar();ttk.Label(center,textvariable=self.filename,wraplength=650,padding=6).pack(fill='x')
        controls=ttk.Frame(center);controls.pack(fill='x',pady=5)
        ttk.Button(controls,text='Mở bản gốc',command=self.open_original).pack(side='left')
        ttk.Button(controls,text='Trang trước',command=lambda:self.change_page(-1)).pack(side='left',padx=4)
        ttk.Button(controls,text='Trang sau',command=lambda:self.change_page(1)).pack(side='left')
        ttk.Button(controls,text='+',width=3,command=lambda:self.zoom(1.25)).pack(side='left',padx=(8,2))
        ttk.Button(controls,text='−',width=3,command=lambda:self.zoom(.8)).pack(side='left')
        self.page_status=tk.StringVar();ttk.Label(controls,textvariable=self.page_status).pack(side='right')
        canvas_frame=ttk.Frame(center);canvas_frame.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(canvas_frame,background='#e6eaf0',highlightthickness=0)
        sy=ttk.Scrollbar(canvas_frame,orient='vertical',command=self.canvas.yview)
        sx=ttk.Scrollbar(center,orient='horizontal',command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        self.canvas.pack(side='left',fill='both',expand=True);sy.pack(side='right',fill='y');sx.pack(fill='x')
        self.canvas.bind('<MouseWheel>',lambda e:self.canvas.yview_scroll(-int(e.delta/120),'units'))
        book=ttk.Notebook(right);book.pack(fill='both',expand=True,padx=(12,0))
        quick=ttk.Frame(book,padding=14);details=ttk.Frame(book,padding=14)
        book.add(quick,text='Chốt nhanh');book.add(details,text='Thông tin đã có')
        self.reviewer=tk.StringVar(value=reviewer);self.date=tk.StringVar();self.suggestion=tk.StringVar();self.checked=tk.BooleanVar()
        ttk.Label(quick,text='Mã người duyệt (nhập một lần)').pack(anchor='w')
        ttk.Entry(quick,textvariable=self.reviewer).pack(fill='x',pady=(5,18))
        ttk.Label(quick,text='Ngày văn bản xác nhận',font=('Segoe UI',12,'bold')).pack(anchor='w')
        self.date_entry=ttk.Entry(quick,textvariable=self.date,font=('Segoe UI',16));self.date_entry.pack(fill='x',pady=7)
        ttk.Label(quick,text='DD/MM/YYYY hoặc YYYY-MM-DD',foreground='#61718a').pack(anchor='w')
        ttk.Label(quick,textvariable=self.suggestion,wraplength=360,padding=(0,16)).pack(fill='x')
        ttk.Button(quick,text='Dùng ngày gợi ý (F2)',command=self.use_suggestion).pack(fill='x')
        self.family_summary=tk.StringVar();ttk.Label(quick,textvariable=self.family_summary,wraplength=360,padding=(0,18)).pack(fill='x')
        ttk.Checkbutton(quick,text='Đã đối chiếu ngày và metadata với bản gốc',variable=self.checked).pack(anchor='w',pady=12)
        ttk.Label(quick,text='Ghi chú (nếu cần)').pack(anchor='w')
        self.notes=tk.Text(quick,height=4,wrap='word',font=('Segoe UI',10));self.notes.pack(fill='x',pady=6)
        self.notes.bind('<<Modified>>',self.notes_changed)
        ttk.Button(quick,text='Chốt và tiếp (Ctrl+Enter)',command=self.approve).pack(fill='x',pady=(20,7))
        ttk.Button(quick,text='Lưu nháp (Ctrl+S)',command=self.save_draft).pack(fill='x')
        self.info={}
        for key,label in LABELS.items():
            ttk.Label(details,text=label).pack(anchor='w',pady=(8,3))
            var=tk.StringVar();self.info[key]=var
            ttk.Entry(details,textvariable=var).pack(fill='x');var.trace_add('write',self.mark_dirty)
        ttk.Label(details,text='Các giá trị cũ được giữ lại. Chỉnh tại đây nếu cần; nhóm đề xuất vẫn cần rà riêng.',wraplength=350,padding=(0,16)).pack(fill='x')
        for var in [self.date,self.reviewer]:var.trace_add('write',self.mark_dirty)
        bottom=ttk.Frame(root,padding=12);bottom.pack(fill='x')
        ttk.Button(bottom,text='Trước (PgUp)',command=lambda:self.navigate(-1)).pack(side='left')
        ttk.Button(bottom,text='Tiếp / bỏ qua (PgDn)',command=lambda:self.navigate(1)).pack(side='left',padx=8)
        ttk.Button(bottom,text='Tới văn bản chưa chốt',command=self.next_unapproved).pack(side='left')
        ttk.Label(bottom,text='Chỉ chốt metadata trong biểu này; chưa áp dụng manifest hoặc chốt gold.').pack(side='right')
        root.bind('<F2>',lambda e:self.use_suggestion());root.bind('<Control-s>',lambda e:self.save_draft())
        root.bind('<Control-Return>',lambda e:self.approve());root.bind('<Prior>',lambda e:self.navigate(-1));root.bind('<Next>',lambda e:self.navigate(1))
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.show()

    def mark_dirty(self,*args):
        if not self.loading:self.dirty=True

    def notes_changed(self,event):
        if self.notes.edit_modified():self.mark_dirty();self.notes.edit_modified(False)

    def show(self):
        self.loading=True;row=self.session.rows[self.index];p=self.session.progress()
        self.status.set(f'Văn bản {self.index+1}/{p["total"]}     Đã chốt {p["approved"]}/{p["total"]}')
        self.filename.set(Path(row['filename']).name);self.date.set(row['doc_date']);self.checked.set(False)
        source=row['date_suggestion_source'] or 'Không có nguồn gợi ý'
        self.suggestion.set('Ngày gợi ý: '+(row['date_suggestion'] or 'Chưa có — xem trên bản gốc')+'\n'+source[:180])
        self.family_summary.set('Nhóm hiện tại: '+row['family_id']+'\n'+row['family_suggestions'][:220])
        for key,var in self.info.items():var.set(row[key])
        self.notes.delete('1.0','end');self.notes.insert('1.0',row['review_notes']);self.notes.edit_modified(False)
        self.tree.selection_set(str(self.index));self.tree.see(str(self.index));self.loading=False;self.dirty=False
        self.page=0;self.scale=1.;self.root.update_idletasks();self.render_page();self.date_entry.focus_set()

    def render_page(self):
        try:
            path=self.session.source(self.session.rows[self.index])
            self.canvas.delete('all');self.canvas.yview_moveto(0);self.canvas.xview_moveto(0)
            if path.suffix.lower()!='.pdf':
                self.canvas.create_text(25,35,text='Chọn “Mở bản gốc” để xem tài liệu.',anchor='nw');self.page_status.set('');return
            import fitz
            from PIL import Image,ImageTk
            with fitz.open(path) as pdf:
                self.page=max(0,min(self.page,len(pdf)-1));page=pdf[self.page]
                zoom=max(500,self.canvas.winfo_width()-18)*self.scale/page.rect.width
                pix=page.get_pixmap(matrix=fitz.Matrix(zoom,zoom),colorspace=fitz.csRGB,alpha=False)
                self.photo=ImageTk.PhotoImage(Image.frombytes('RGB',[pix.width,pix.height],pix.samples))
                self.canvas.create_image(0,0,image=self.photo,anchor='nw');self.canvas.configure(scrollregion=(0,0,pix.width,pix.height))
                self.page_status.set(f'Trang {self.page+1}/{len(pdf)}')
        except Exception as exc:
            self.canvas.create_text(25,35,text='Không hiển thị được bản xem trước.\n'+str(exc),anchor='nw',width=550)

    def change_page(self,delta):self.page+=delta;self.render_page()

    def zoom(self,factor):self.scale=max(.5,min(2.5,self.scale*factor));self.render_page()

    def open_original(self):
        try:os.startfile(self.session.source(self.session.rows[self.index]))
        except (OSError,ValueError) as exc:self.messagebox.showerror('Không mở được',str(exc))

    def use_suggestion(self):
        value=self.session.rows[self.index]['date_suggestion']
        if value:
            try:self.date.set(normalize_date(value));self.date_entry.focus_set()
            except ValueError as exc:self.messagebox.showerror('Ngày gợi ý chưa hợp lệ',str(exc))

    def save(self,approve=False):
        values={k:v.get() for k,v in self.info.items()}
        values.update(doc_date=self.date.get(),reviewer_id=self.reviewer.get(),review_notes=self.notes.get('1.0','end-1c'))
        try:
            self.session.save(self.index,values,approve,self.checked.get())
            row=self.session.rows[self.index]
            self.tree.item(str(self.index),values=('Đã chốt' if row['review_status']=='approved' else 'Chưa chốt',))
            p=self.session.progress();self.status.set(f'Văn bản {self.index+1}/{p["total"]}     Đã chốt {p["approved"]}/{p["total"]}')
            self.dirty=False;return True
        except (ValueError,OSError) as exc:self.messagebox.showerror('Chưa lưu được',str(exc));return False

    def save_draft(self):return self.save(False)

    def approve(self):
        if self.save(True):
            if self.session.progress()['approved']==len(self.session.rows):self.messagebox.showinfo('Đã xong','Đã chốt metadata của toàn bộ lô. Chưa tự áp dụng vào manifest.');return
            self.next_unapproved(skip_prompt=True)

    def before_move(self):
        if not self.dirty:return True
        answer=self.messagebox.askyesnocancel('Chưa lưu','Lưu nháp trước khi chuyển văn bản?')
        return self.save(False) if answer else answer is False

    def navigate(self,delta):
        target=self.index+delta
        if 0<=target<len(self.session.rows) and self.before_move():self.index=target;self.show()

    def select_document(self,event):
        selected=self.tree.selection()
        if self.loading or not selected or int(selected[0])==self.index:return
        target=int(selected[0])
        if self.before_move():self.index=target;self.show()
        else:
            self.loading=True;self.tree.selection_set(str(self.index));self.loading=False

    def next_unapproved(self,skip_prompt=False):
        if not skip_prompt and not self.before_move():return
        for offset in range(1,len(self.session.rows)+1):
            target=(self.index+offset)%len(self.session.rows)
            if self.session.rows[target]['review_status']!='approved':self.index=target;self.show();return

    def close(self):
        if self.before_move():self.root.destroy()


def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=DEFAULT_INPUT)
    parser.add_argument('--reviewer-id',default='')
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--force-unlock',action='store_true',help='Chỉ dùng khi chắc chắn không còn cửa sổ tool đang chạy.')
    args=parser.parse_args()
    session=HoldoutSession(args.input)
    if args.check:print(json.dumps(session.progress(),ensure_ascii=True));return
    session.open(args.force_unlock)
    try:
        import tkinter as tk
        root=tk.Tk();MetadataTool(root,session,args.reviewer_id);root.mainloop()
    finally:session.close()


if __name__=='__main__':
    try:main()
    except (OSError,ValueError) as exc:raise SystemExit('LỖI: '+str(exc))
