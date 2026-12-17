"""Desktop đối chiếu gold/prediction E5, sửa ghép, xác nhận và lưu riêng."""
import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import e5_match_review_core as core


class Workbench:
    def __init__(self,root,session):
        import tkinter as tk
        from tkinter import ttk,messagebox
        from tkinter.scrolledtext import ScrolledText
        self.tk,self.ttk,self.box=tk,ttk,messagebox;self.root,self.session=root,session;self.current=None;self.dirty=False;self.loading=False
        root.title('Đối chiếu matching E5 — giữ đủ cặp / bỏ sót / output thừa')
        root.geometry(f'{min(1600,root.winfo_screenwidth()-50)}x{min(970,root.winfo_screenheight()-80)}')
        top=ttk.Frame(root,padding=8);top.pack(fill='x')
        self.status=tk.StringVar();ttk.Label(top,textvariable=self.status).pack(side='left')
        ttk.Label(top,text='Mã người duyệt:').pack(side='left',padx=10)
        self.reviewer=tk.StringVar(value=session.state['preferred_reviewer']);ttk.Entry(top,textvariable=self.reviewer,width=16).pack(side='left')
        ttk.Button(top,text='Xuất tiến độ',command=self.export).pack(side='right')
        self.score_button=ttk.Button(top,text='Chấm E5 khi đủ review',command=self.score);self.score_button.pack(side='right',padx=5)
        ttk.Label(root,text='Đây là matching đề xuất, chưa phải metric. F5 xác nhận hàng đang xem; có thể sửa ghép trước khi xác nhận.',padding=5).pack(fill='x')
        documents=ttk.Frame(root,padding=5);documents.pack(fill='x')
        ttk.Label(documents,text='Văn bản (gồm cả không có task):').pack(side='left')
        self.document=tk.StringVar(value='Tất cả văn bản')
        document_choice=ttk.Combobox(documents,textvariable=self.document,values=['Tất cả văn bản']+list(session.documents),state='readonly',width=105)
        document_choice.pack(side='left',fill='x',expand=True);document_choice.bind('<<ComboboxSelected>>',self.change_document)
        ttk.Button(documents,text='Xác nhận độ phủ theo lô',command=self.confirm_all_coverage).pack(side='right')
        body=ttk.Panedwindow(root,orient='horizontal');body.pack(fill='both',expand=True)
        nav=ttk.Frame(body,width=270);main=ttk.Frame(body);body.add(nav,weight=0);body.add(main,weight=1)
        self.filter=tk.StringVar(value='Chưa rà')
        combo=ttk.Combobox(nav,textvariable=self.filter,state='readonly',values=['Chưa rà','Tất cả','Cặp đề xuất','Gold chưa ghép','Output chưa ghép'])
        combo.pack(fill='x');combo.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        self.tree=ttk.Treeview(nav,show='tree',selectmode='browse');self.tree.pack(fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',self.select)
        controls=ttk.Frame(main,padding=5);controls.pack(fill='x')
        self.alternative=tk.StringVar();self.choices={}
        self.alternative_box=ttk.Combobox(controls,textvariable=self.alternative,state='readonly',width=95);self.alternative_box.pack(side='left',fill='x',expand=True)
        ttk.Button(controls,text='Đổi / tách cặp',command=self.change_pair).pack(side='left')
        ttk.Button(controls,text='Mở PDF gốc',command=self.open_pdf).pack(side='left')
        ttk.Button(controls,text='Đủ trang & đủ task',command=self.confirm_document).pack(side='left')
        columns=ttk.Panedwindow(main,orient='horizontal');columns.pack(fill='both',expand=True)
        self.texts=[]
        for label in ['THAM CHIẾU ĐÃ REVIEW','PREDICTION TỪ PDF GỐC']:
            frame=ttk.Frame(columns);columns.add(frame,weight=1);ttk.Label(frame,text=label).pack()
            text=ScrolledText(frame,wrap='word',font=('Segoe UI',10));text.pack(fill='both',expand=True);self.texts.append(text)
        flags=ttk.Frame(main,padding=8);flags.pack(fill='x');self.flags={};self.flag_widgets={}
        names=dict(task_correct='Đúng nhiệm vụ',actor_correct='Đúng chủ thể',deadline_correct='Đúng hạn',deliverable_correct='Đúng sản phẩm',unit_correct='Đúng phòng')
        for key,label in names.items():
            variable=tk.BooleanVar();self.flags[key]=variable
            widget=ttk.Checkbutton(flags,text=label,variable=variable,command=self.changed);widget.pack(side='left',padx=6);self.flag_widgets[key]=widget
        self.note=tk.StringVar();ttk.Label(main,textvariable=self.note,wraplength=1100).pack(fill='x')
        bottom=ttk.Frame(root,padding=8);bottom.pack(fill='x')
        self.reason=tk.StringVar(value='Đã đối chiếu nội dung nguồn, quan hệ nhiệm vụ và các trường của cặp hoặc hàng không ghép.')
        ttk.Entry(bottom,textvariable=self.reason).pack(fill='x')
        self.checked=tk.BooleanVar();ttk.Checkbutton(bottom,text='Đã kiểm hàng đang xem, kể cả trường hợp không ghép',variable=self.checked).pack(side='left')
        self.reason.trace_add('write',lambda *a:self.changed())
        ttk.Button(bottom,text='LƯU & TIẾP — F5',command=self.save).pack(side='right')
        ttk.Button(bottom,text='Rà danh sách chưa ghép cùng văn bản',command=self.review_unmatched).pack(side='right',padx=6)
        root.bind('<F5>',lambda e:self.quick_save());root.protocol('WM_DELETE_WINDOW',self.close)
        self.refresh();key=session.state.get('last_row');ids=list(self.rows)
        if ids:self.show(key if key in self.rows else ids[0])

    def changed(self):
        if not self.loading:self.dirty=True;self.checked.set(False)

    def refresh(self):
        self.rows=self.session.rows();self.loading=True;self.tree.delete(*self.tree.get_children())
        for key,r in self.rows.items():
            if self.document.get()!='Tất cả văn bản' and r['document_id']!=self.document.get():continue
            mode=self.filter.get()
            if mode=='Chưa rà' and key in self.session.state['reviews']:continue
            if mode=='Cặp đề xuất' and r['kind']!='proposed_pair':continue
            if mode=='Gold chưa ghép' and r['kind']!='proposed_FN':continue
            if mode=='Output chưa ghép' and r['kind']!='proposed_FP':continue
            label={'proposed_pair':'Cặp','proposed_FN':'Gold chưa ghép','proposed_FP':'Output chưa ghép'}[r['kind']]
            task=self.session.gold.get(r['gold_task_id']) or self.session.pred[r['pred_task_id']]
            self.tree.insert('','end',iid=key,text=('✓ ' if key in self.session.state['reviews'] else '')+label+' | '+task['task_text'][:65])
        p=self.session.progress();self.status.set(f'Đã rà {p["reviewed"]}/{p["rows"]} | Cặp {p["pairs"]} | Chưa ghép G/P {p["FN"]}/{p["FP"]} | Đủ nguồn {p["documents_checked"]}/{p["documents"]}')
        self.score_button.configure(state='normal' if not p['pending'] and not p['waiting_gold_unit'] and p['documents'] and p['documents_checked']==p['documents'] else 'disabled')
        self.loading=False

    def show(self,key):
        self.current=key;self.loading=True;row=self.rows[key]
        g=self.session.gold.get(row['gold_task_id']);p=self.session.pred.get(row['pred_task_id'])
        for text,value in zip(self.texts,[g,p]):
            text.configure(state='normal');text.delete('1.0','end')
            if value:
                labels=dict(source_actor='Chủ thể trong nguồn',deadline_raw='Thời hạn nguyên văn',deadline_iso='Ngày ISO',deadline_type='Loại thời hạn',
                    deliverable='Sản phẩm',gold_unit='Phòng tham chiếu',pred_unit='Phòng dự đoán')
                display='\n'.join(label+': '+(value.get(k) or '(trống)') for k,label in labels.items() if k not in {'gold_unit','pred_unit'} or k in value)
                locations='; '.join(dict.fromkeys(ref['source_location'] for ref in value.get('evidence',{}).get('task_text',[])))
                text.insert('1.0','NỘI DUNG NHIỆM VỤ\n'+value['task_text']+'\n\n'+display+'\n\nNguồn: '+locations+'\nMã: '+value['task_id'])
            else:text.insert('1.0','Không có bên tương ứng — giữ trong inventory để tính FN/FP sau khi chốt.')
            text.configure(state='disabled')
        record=self.session.state['reviews'].get(key);flags=record['flags'] if record else row['proposed_flags']
        paired=bool(g and p);self.waiting_unit=bool(paired and g['routing_status']=='pending')
        for field,var in self.flags.items():
            var.set(flags[field]=='1');self.flag_widgets[field].configure(state='normal' if paired and not(field=='unit_correct' and self.waiting_unit) else 'disabled')
        self.checked.set(bool(record));self.reason.set(record['rationale'] if record else 'Đã đối chiếu nội dung nguồn, quan hệ nhiệm vụ và các trường của cặp hoặc hàng không ghép.')
        self.note.set('Phòng gold còn chờ: lưu các tiêu chí khác trước, không tự coi phòng trống là đúng.' if self.waiting_unit else
            'Các ô đánh dấu ban đầu chỉ là gợi ý so khớp máy; cần kiểm trước khi lưu.')
        self.choices={'Không ghép — tách thành gold/prediction chưa ghép':''}
        if g:
            candidates=sorted((v for v in self.session.pred.values() if v['document_id']==g['document_id']),key=lambda v:-core.matching.similarity(g,v))
            for candidate in candidates:self.choices[candidate['task_id']+' | '+candidate['task_text'][:75]]=candidate['task_id']
        self.alternative_box.configure(values=list(self.choices));self.alternative.set(next((k for k,v in self.choices.items() if v==row['pred_task_id']),next(iter(self.choices))))
        self.loading=False;self.dirty=False

    def before_move(self):
        return not self.dirty or self.box.askyesno('Có phần đánh dấu chưa lưu','Bỏ phần chưa lưu để chuyển?')

    def active_document(self):
        if self.document.get()!='Tất cả văn bản':return self.document.get()
        if self.current:return self.rows[self.current]['document_id']
        raise ValueError('Chọn văn bản trước.')

    def change_document(self,event=None):
        if not self.before_move():return
        self.refresh();ids=self.tree.get_children()
        if ids:self.show(ids[0])
        else:
            self.current=None;self.loading=True
            for text in self.texts:
                text.configure(state='normal');text.delete('1.0','end');text.insert('1.0','Không có hàng trong bộ lọc này. Có thể mở PDF và xác nhận độ phủ nguồn của văn bản âm.');text.configure(state='disabled')
            self.loading=False;self.dirty=False

    def select(self,event=None):
        selected=self.tree.selection()
        if self.loading or not selected or selected[0]==self.current:return
        if self.before_move():self.show(selected[0])

    def change_pair(self):
        row=self.rows[self.current]
        if not row['gold_task_id']:self.box.showinfo('Chọn gold','Chọn một hàng gold rồi chọn prediction tương ứng.');return
        if not self.box.askyesno('Đổi matching','Thay cặp và hủy xác nhận cũ của các hàng bị ảnh hưởng? Không xóa gold/prediction.'):return
        try:self.session.set_pair(row['gold_task_id'],self.choices[self.alternative.get()],self.reviewer.get());self.refresh();self.show('G:'+row['gold_task_id'])
        except ValueError as exc:self.box.showerror('Chưa đổi',str(exc))

    def quick_save(self):self.checked.set(True);self.save()

    def save(self):
        if not self.current:self.box.showinfo('Không có hàng','Chọn một hàng matching hoặc xác nhận độ phủ của văn bản đang chọn.');return
        try:
            flags={k:str(int(v.get())) for k,v in self.flags.items()}
            if self.waiting_unit:flags['unit_correct']=''
            self.session.save(self.current,flags,self.reviewer.get(),self.reason.get(),self.checked.get())
            self.refresh();pending=[k for k in self.tree.get_children() if k not in self.session.state['reviews']]
            if pending:self.show(pending[0])
            else:self.box.showinfo('Đã lưu','Đã lưu hàng. Đổi bộ lọc hoặc xuất tiến độ. Chưa tự tạo metric E5.')
        except (ValueError,OSError) as exc:self.box.showerror('Chưa lưu',str(exc))

    def export(self):
        try:self.box.showinfo('Đã xuất',str(self.session.export()))
        except (ValueError,OSError) as exc:self.box.showerror('Chưa xuất',str(exc))

    def open_pdf(self):
        try:
            import os
            document=self.session.documents[self.active_document()]
            source=(self.session.root/document['filename']).resolve()
            if not source.is_relative_to(self.session.root) or core.pipeline.sha(source)!=document['file_sha256']:raise ValueError('PDF khác hash.')
            os.startfile(source)
        except (KeyError,ValueError,OSError) as exc:self.box.showerror('Chưa mở PDF',str(exc))

    def confirm_document(self):
        try:document=self.active_document()
        except ValueError as exc:self.box.showerror('Chọn văn bản',str(exc));return
        if not self.box.askyesno('Xác nhận độ phủ nguồn','Bạn đã rà mọi trang PDF và danh sách nhiệm vụ của văn bản này, gồm cả nội dung bị máy bỏ sót? Đây là xác nhận của bạn, không phải máy tự đánh dấu.'):
            return
        try:self.session.confirm_document_coverage(document,self.reviewer.get(),'Người dùng xác nhận đã đối chiếu đủ trang và danh sách nhiệm vụ trong tool matching.',True);self.refresh()
        except (ValueError,KeyError,OSError) as exc:self.box.showerror('Chưa xác nhận',str(exc))

    def review_unmatched(self):
        from tkinter.scrolledtext import ScrolledText
        try:document=self.active_document()
        except ValueError as exc:self.box.showerror('Chọn văn bản',str(exc));return
        rows=self.session.rows()
        selected=[r for key,r in rows.items() if r['document_id']==document and
            not(r['gold_task_id'] and r['pred_task_id']) and key not in self.session.state['reviews']]
        if not selected:self.box.showinfo('Đã rà','Không còn hàng chưa ghép cần xác nhận trong văn bản này.');return
        window=self.tk.Toplevel(self.root);window.title('Đối chiếu mọi hàng chưa ghép của một văn bản');window.geometry('1050x750')
        text=ScrolledText(window,wrap='word',font=('Segoe UI',11));text.pack(fill='both',expand=True)
        for i,row in enumerate(selected,1):
            record=self.session.gold[row['gold_task_id']] if row['gold_task_id'] else self.session.pred[row['pred_task_id']]
            text.insert('end',f'{i}. {row["kind"]} | {record["task_id"]}\n{record["task_text"]}\n\n')
        text.configure(state='disabled')
        self.ttk.Label(window,text='Nếu có hàng nên ghép, đóng cửa sổ này và sửa cặp trước. Không loại output khỏi inventory.').pack(fill='x')
        def accept():
            try:
                self.session.confirm_unmatched_document(document,self.reviewer.get(),
                    'Người dùng đã đối chiếu danh sách các hàng chưa ghép của văn bản và xác nhận theo lô.',True)
                window.destroy();self.refresh()
            except (ValueError,OSError) as exc:self.box.showerror('Chưa lưu',str(exc))
        self.ttk.Button(window,text='Tôi đã đối chiếu toàn bộ danh sách — lưu xác nhận theo lô',command=accept).pack(pady=6)

    def confirm_all_coverage(self):
        from tkinter.scrolledtext import ScrolledText
        window=self.tk.Toplevel(self.root);window.title('Xác nhận phạm vi nguồn đã rà — theo lô');window.geometry('1100x720')
        self.ttk.Label(window,text='Chỉ xác nhận nếu bạn đã đối chiếu đủ mọi trang và danh sách nhiệm vụ của toàn bộ tài liệu bên dưới. '
            'Có thể tái dùng việc đã rà trước đó; đây không phải máy tự kết luận đủ nhiệm vụ.',wraplength=1040,padding=10).pack(fill='x')
        text=ScrolledText(window,wrap='word',font=('Segoe UI',11));text.pack(fill='both',expand=True)
        for i,(key,d) in enumerate(self.session.documents.items(),1):
            count=sum(r['document_id']==key for r in self.session.gold.values())
            text.insert('end',f'{i}. {Path(d["filename"]).name} | {count} task cấp xã tham chiếu\n')
        text.configure(state='disabled')
        def accept():
            try:
                self.session.confirm_coverage_batch(self.reviewer.get(),
                    'Người dùng xác nhận theo lô đã rà đủ các trang nguồn và danh sách nhiệm vụ của toàn bộ tài liệu được liệt kê trong tool matching.',True)
                window.destroy();self.refresh()
            except (ValueError,OSError) as exc:self.box.showerror('Chưa ghi nhận',str(exc))
        self.ttk.Button(window,text='Tôi xác nhận đã rà đủ nguồn và danh sách nhiệm vụ của toàn bộ tài liệu trên',command=accept).pack(pady=10)

    def score(self):
        try:self.box.showinfo('Đã chấm',str(self.session.score()))
        except (ValueError,OSError) as exc:self.box.showerror('Chưa đủ điều kiện chấm',str(exc))

    def close(self):
        if self.before_move():self.session.close();self.root.destroy()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--folder',type=Path,default=core.DEFAULT);parser.add_argument('--check',action='store_true')
    args=parser.parse_args();session=core.Session(args.folder)
    if args.check:print(json.dumps(session.progress(),ensure_ascii=True));return
    session.open()
    try:
        import tkinter as tk
        from review_e5_coverage import configure_display
        configure_display();root=tk.Tk();Workbench(root,session);root.mainloop()
    finally:session.close()


if __name__=='__main__':
    try:main()
    except (ValueError,OSError) as exc:
        if Path(sys.executable).name.lower()=='pythonw.exe':
            import tkinter as tk
            from tkinter import messagebox
            root=tk.Tk();root.withdraw();messagebox.showerror('Chưa mở được matching E5',str(exc));root.destroy()
        raise SystemExit(str(exc))
