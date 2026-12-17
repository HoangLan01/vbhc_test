"""Review và GUI dùng fixture riêng; không bấm xác nhận trên79 đề xuất thật."""
import copy
import csv
import json
import unittest

import test_e5_coverage_packet as fixtures
import e5_coverage_review_core as core


class CoverageReviewTests(unittest.TestCase):
    setUp=fixtures.CoveragePacketTests.setUp
    tearDown=fixtures.CoveragePacketTests.tearDown
    run_build=fixtures.CoveragePacketTests.run_build

    def session(self):
        self.run_build()
        return core.Session(self.output,self.spec_path,self.root)

    def test_review_save_resume_backup_export_and_originals_unchanged(self):
        session=self.session();key=next(iter(session.rows));row=session.row(key)
        before={k:core.packet.sha(p) for k,p in self.inputs.items()}
        session.open()
        try:
            edit=session.make_edit(key,row['fields'])
            with self.assertRaises(ValueError):session.save(edit,'SYNTHETIC','Đã rà fixture.',False)
            self.assertEqual(session.progress()['reviewed'],0)
            session.save(edit,'SYNTHETIC','Đã rà fixture.',True)
            self.assertEqual(session.progress()['reviewed'],1)
            self.assertEqual(len(list((session.path/'backups').glob('*.json'))),1)
            export=session.export()
            data=json.loads((export/'review_decisions.json').read_text(encoding='utf-8'))
            self.assertFalse(data['original_gold_modified'])
            self.assertFalse(data['semantic_coverage_approved'])
        finally:session.close()
        resumed=core.Session(self.output,self.spec_path,self.root)
        self.assertEqual(resumed.row(key)['fields'],row['fields'])
        self.assertEqual(resumed.progress()['reviewed'],1)
        self.assertEqual(before,{k:core.packet.sha(p) for k,p in self.inputs.items()})

    def test_ambiguous_or_absent_edit_requires_explicit_source_selection(self):
        session=self.session();key=next(iter(session.rows));values=copy.deepcopy(session.row(key)['fields'])
        values['source_actor']='KHÔNG CÓ TRONG NGUỒN'
        with self.assertRaises(core.FieldSourceError):session.make_edit(key,values)
        values['source_actor']='o'
        with self.assertRaises(core.FieldSourceError):session.make_edit(key,values)
        start=session.row(key)['context_text'].index('o')
        text,refs=session.selection(key,start,start+1)
        edit=session.make_edit(key,values,{'source_actor':refs})
        self.assertEqual(edit['fields']['source_actor'],text)

    def test_exclusion_is_not_confirmation_of_field_absences_and_unknown_scope_blocks_keep(self):
        session=self.session();key=next(iter(session.rows));values=copy.deepcopy(session.row(key)['fields'])
        values['commune_relevance']=''
        with self.assertRaises(ValueError):session.make_edit(key,values)
        edit=session.make_edit(key,values,action='exclude')
        session.open()
        try:session.save(edit,'SYNTHETIC','Loại fixture.',True)
        finally:session.close()
        self.assertFalse(session.state['reviews'][key]['field_absences_checked'])

    def test_concurrent_window_and_changed_source_fail_closed(self):
        session=self.session();session.open()
        try:
            other=core.Session(self.output,self.spec_path,self.root)
            with self.assertRaises((ValueError,OSError)):other.open()
            key=next(iter(session.rows));edit=session.make_edit(key,session.row(key)['fields'])
            self.inputs['segments'].write_text('CHANGED',encoding='utf-8')
            with self.assertRaises(ValueError):session.save(edit,'SYNTHETIC','Đã rà fixture.',True)
            self.assertEqual(session.progress()['reviewed'],0)
        finally:session.close()

    def test_GUI_fixture_fields_pdf_and_save_resume(self):
        import tkinter as tk
        import pymupdf
        from review_e5_coverage import Workbench
        pdf=pymupdf.open();page=pdf.new_page();page.insert_text((50,60),'SYNTHETIC E5 REVIEW ONLY')
        self.pdf.write_bytes(pdf.tobytes());pdf.close()
        with self.inputs['documents'].open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=['document_id','filename','file_sha256']);writer.writeheader()
            writer.writerow(dict(document_id='D',filename='data/raw/synthetic.pdf',file_sha256=core.packet.sha(self.pdf)))
        self.spec['input_hashes']['documents']=core.packet.sha(self.inputs['documents'])
        session=self.session();session.open();root=tk.Tk();root.withdraw()
        try:
            app=Workbench(root,session,'SYNTHETIC_GUI')
            old_info,old_error=app.messagebox.showinfo,app.messagebox.showerror
            app.messagebox.showinfo=lambda *a,**k:None
            errors=[];app.messagebox.showerror=lambda *a,**k:errors.append(a)
            key=app.current
            app.tabs.select(1);root.update()
            self.assertEqual(app.pdf.error,'')
            app.scope.set('Chưa chốt');app.checked.set(True)
            self.assertFalse(app.save(False));self.assertEqual(session.progress()['reviewed'],0)
            app.scope.set('1 — Thuộc trách nhiệm cấp xã');app.checked.set(True)
            self.assertTrue(app.save(False));self.assertEqual(session.progress()['reviewed'],1)
            self.assertEqual(session.row(key)['fields']['commune_relevance'],'1')
            self.assertGreater(len(errors),0)
            root.update()
        finally:
            if 'old_info' in locals():app.messagebox.showinfo=old_info;app.messagebox.showerror=old_error
            if 'app' in locals() and app.pdf.resize_job:
                try:app.pdf.canvas.after_cancel(app.pdf.resize_job)
                except tk.TclError:pass
            root.destroy();session.close()


if __name__=='__main__':unittest.main()
