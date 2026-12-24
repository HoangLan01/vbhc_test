"""Kiểm OCR song song bằng PDF tổng hợp (chữ hư cấu); không đọc tài liệu thật."""
import hashlib
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/govdoc/backend'))
import fast_runtime as fast
import research_runtime as research

LINES = ['KẾ HOẠCH tổng hợp phục vụ kiểm thử', 'UBND các phường rà soát danh sách, gửi trước ngày 15/01/2027.',
         'Các đơn vị báo cáo kết quả hằng tháng về Phòng Kinh tế.']


def tesseract_available():
    try:
        import pytesseract
        fast.workflow_module().configure_tesseract()
        return {'vie', 'eng'}.issubset(set(pytesseract.get_languages()))
    except Exception:
        return False


def make_pdf(path, layout):
    """layout: chuỗi ký tự, mỗi ký tự một trang: n = có lớp chữ, i = ảnh chữ (scan), b = trang trắng."""
    import pymupdf
    from PIL import Image, ImageDraw, ImageFont
    font_path = Path(r'C:\Windows\Fonts\arial.ttf')
    font = ImageFont.truetype(str(font_path), 30) if font_path.exists() else ImageFont.load_default()
    doc = pymupdf.open()
    for number, kind in enumerate(layout, 1):
        page = doc.new_page(width=595, height=842)
        if kind == 'n':
            page.insert_text((60, 80), f'Trang {number} có lớp chữ gốc, đủ dài để không cần OCR.', fontsize=11)
        elif kind == 'i':
            image = Image.new('L', (1240, 1754), 255)
            draw = ImageDraw.Draw(image)
            for row, line in enumerate([f'Trang {number}'] + LINES):
                draw.text((100, 120 + 70 * row), line, fill=0, font=font)
            png = Path(path).with_suffix(f'.{number}.png')
            image.save(png)
            page.insert_image(page.rect, filename=str(png))
            png.unlink()
    doc.save(path)
    return path


def config(workers):
    return dict(detection='phobert', checkpoint='ckpt', extractor='fixture', embedding_path='emb', ocr_workers=workers)


class Concurrency:
    """OCR giả: đếm số lượt chạy đồng thời; chữ phụ thuộc nội dung ảnh để kiểm thứ tự trang."""

    def __init__(self, delay=.05):
        self.delay, self.now, self.peak, self.lock = delay, 0, 0, threading.Lock()

    def __call__(self, png):
        with self.lock:
            self.now += 1
            self.peak = max(self.peak, self.now)
        time.sleep(self.delay)
        with self.lock:
            self.now -= 1
        return 'OCR tổng hợp ' + hashlib.sha1(png).hexdigest()[:12] + ' nội dung đủ dài cho một trang'


class ParallelOCRTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def sequential(self, pdf, fake):
        """Đường cũ (ResearchAI) với cùng OCR giả để so sánh cách ghép block."""
        workflow = fast.workflow_module()
        with patch.object(workflow, 'ocr_page', lambda page: fake(fast.render_png(page))):
            return research.ResearchAI(self.root, config(1)).read_document(pdf, ocr=True)

    def test_parallel_matches_sequential_and_limits_concurrency(self):
        pdf = make_pdf(self.root / 'a.pdf', 'niiibniiiin')
        fake = Concurrency()
        with patch.object(fast, 'tesseract_png', fake), patch.object(fast, 'available_mb', return_value=None):
            ai = fast.FastResearchAI(self.root, config(3))
            blocks = ai.read_document(pdf, ocr=True)
        self.assertLessEqual(fake.peak, 3)
        self.assertGreater(fake.peak, 1)
        self.assertEqual(blocks, self.sequential(pdf, Concurrency(0)))
        last = ai.status()['last_ocr']
        self.assertEqual((last['pages'], last['ocr_pages'], last['fallback_pages']), (11, 8, 0))   # 3 trang chữ gốc; 7 trang ảnh + 1 trang trắng cần OCR
        self.assertEqual(last['ocr_pages_without_text'], 0)   # OCR giả trả chữ cả cho trang trắng

    def test_error_cancels_queued_pages(self):
        pdf = make_pdf(self.root / 'c.pdf', 'i' * 12)
        started = []

        def failing(png):
            started.append(1)
            time.sleep(.05)
            raise RuntimeError('Tesseract lỗi giả')
        with patch.object(fast, 'tesseract_png', failing), patch.object(fast, 'available_mb', return_value=None):
            with self.assertRaises(RuntimeError):
                fast.FastResearchAI(self.root, config(2)).read_document(pdf, ocr=True)
        self.assertLess(len(started), 12)

    def test_limit_is_shared_between_documents(self):
        pdfs = [make_pdf(self.root / f'{k}.pdf', 'iiiiii') for k in 'xy']
        fake = Concurrency(.08)
        with patch.object(fast, 'tesseract_png', fake), patch.object(fast, 'available_mb', return_value=None):
            ai = fast.FastResearchAI(self.root, config(2))
            threads = [threading.Thread(target=ai.read_document, args=(p, True)) for p in pdfs]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertLessEqual(fake.peak, 2)

    def test_low_memory_reduces_workers(self):
        ocr = fast.ParallelOCR(4)
        with patch.object(fast, 'available_mb', return_value=1200), patch('os.cpu_count', return_value=8):
            self.assertEqual(ocr.plan_workers(10)[0], 1)
        two = fast.OCR_RAM_RESERVE_MB + 2 * fast.OCR_MB_PER_WORKER
        with patch.object(fast, 'available_mb', return_value=two), patch('os.cpu_count', return_value=8):
            self.assertEqual(ocr.plan_workers(10)[0], 2)
        with patch.object(fast, 'available_mb', return_value=8000), patch('os.cpu_count', return_value=8):
            self.assertEqual(ocr.plan_workers(10)[0], 4)
            self.assertEqual(ocr.plan_workers(2)[0], 2)

    def test_original_ocr_page_is_restored_after_error(self):
        pdf = make_pdf(self.root / 'e.pdf', 'ii')
        workflow = fast.workflow_module()
        original = workflow.ocr_page
        parser, _, _ = research.research_modules()
        with patch.object(fast, 'tesseract_png', Concurrency(0)), \
             patch.object(parser, 'parse_pdf', side_effect=RuntimeError('lỗi giả')):
            with self.assertRaises(RuntimeError):
                fast.FastResearchAI(self.root, config(2)).read_document(pdf, ocr=True)
        self.assertIs(workflow.ocr_page, original)

    def test_other_document_pages_fall_back_to_original(self):
        pdf = make_pdf(self.root / 'f.pdf', 'i')
        other = make_pdf(self.root / 'g.pdf', 'i')
        workflow = fast.workflow_module()
        parser, _, _ = research.research_modules()
        real_parse = parser.parse_pdf
        calls = []

        def parse_other(path, document_id):
            return real_parse(other, document_id)   # giả lập trang của tài liệu khác lọt vào lúc thay hàm
        with patch.object(fast, 'tesseract_png', Concurrency(0)), \
             patch.object(workflow, 'ocr_page', lambda page: calls.append(page.number) or 'chữ OCR gốc của tài liệu khác'), \
             patch.object(parser, 'parse_pdf', parse_other):
            ai = fast.FastResearchAI(self.root, config(2))
            blocks = ai.read_document(pdf, ocr=True)
        self.assertEqual(calls, [0])
        self.assertEqual(blocks[0]['text'], 'chữ OCR gốc của tài liệu khác')
        self.assertEqual(ai.status()['last_ocr']['fallback_pages'], 1)

    def test_one_worker_or_no_ocr_uses_original_path(self):
        pdf = make_pdf(self.root / 'h.pdf', 'n')
        with patch.object(research.ResearchAI, 'read_document', return_value=['gốc']) as original:
            self.assertEqual(fast.FastResearchAI(self.root, config(1)).read_document(pdf, ocr=True), ['gốc'])
            self.assertEqual(fast.FastResearchAI(self.root, config(4)).read_document(pdf, ocr=False), ['gốc'])
        self.assertEqual(original.call_count, 2)

    def test_page_limit(self):
        pdf = make_pdf(self.root / 'big.pdf', 'b' * (fast.MAX_PDF_PAGES + 1))
        with self.assertRaises(ValueError):
            fast.FastResearchAI(self.root, config(2)).read_document(pdf, ocr=True)


@unittest.skipUnless(tesseract_available(), 'Cần Tesseract với gói vie và eng')
class RealTesseractTests(unittest.TestCase):
    """So khớp từng ký tự với OCR tuần tự thật (workflow.ocr_page)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_replica_equals_workflow_ocr_page(self):
        import pymupdf
        pdf = make_pdf(self.root / 'r.pdf', 'i')
        workflow = fast.workflow_module()
        with pymupdf.open(pdf) as doc:
            self.assertEqual(fast.tesseract_png(fast.render_png(doc[0])), workflow.ocr_page(doc[0]))

    def test_parallel_read_equals_research_ai(self):
        pdf = make_pdf(self.root / 's.pdf', 'iniib')
        expected = research.ResearchAI(self.root, config(1)).read_document(pdf, ocr=True)
        ai = fast.FastResearchAI(self.root, config(4))
        self.assertEqual(ai.read_document(pdf, ocr=True), expected)
        last = ai.status()['last_ocr']
        self.assertEqual((last['fallback_pages'], last['ocr_pages_without_text']), (0, 1))   # 1 trang trắng
        self.assertTrue(any(b['method'] == 'ocr' and 'UBND' in b['text'] for b in expected))


if __name__ == '__main__':
    unittest.main()
