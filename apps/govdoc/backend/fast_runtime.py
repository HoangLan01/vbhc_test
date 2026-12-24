"""Bản chạy nhanh cho GovDoc: giữ mô hình trong RAM và nạp sẵn khi khởi động.

Không thay đổi cách suy luận. Module này dùng nguyên các lớp detector, bộ trích
trường và encoder của research_runtime.py / ai_runtime.py (hai tệp đó bị khóa
mã băm bởi E5 và holdout nên không sửa). Điểm khác duy nhất: ResearchAI gỡ mô
hình khỏi RAM khi chuyển khâu (nhận diện → trích trường → gợi ý phòng), nên mỗi
văn bản phải nạp lại 2–3 mô hình từ đĩa và tính lại SHA-256 của tệp trọng số.
FastResearchAI giữ cả ba mô hình sau lần nạp đầu.

OCR song song (24/12/2026): e5_pipeline.parse_pdf OCR từng trang một. Ở đây các trang
cần OCR được OCR trước bằng nhiều tiến trình Tesseract, rồi chính parse_pdf (tệp khóa
hash) dùng lại kết quả qua workflow.ocr_page. Logic đọc PDF vẫn chỉ có một nguồn; trang
nào thiếu trong bộ đệm thì parse_pdf tự OCR như cũ.
"""
import json
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from io import BytesIO
from pathlib import Path

from ai_runtime import AIUnavailable, EmbeddingEncoder, PhoBERTDetector, ROOT
from research_runtime import (GROUPCV_SCOPE, GroupCVDetector, ResearchAI, StructuredExtractor, local_path,
                              research_modules)

LOAD_ERRORS = (OSError, ValueError, ImportError, RuntimeError, KeyError)

# ---------------------------------------------------------------- OCR song song
# Ba giá trị dưới PHẢI giống workflow.ocr_page (test so khớp từng ký tự với hàm gốc).
OCR_ZOOM = 2
OCR_LANG = 'vie+eng'
OCR_CONFIG = '--psm 3'
NATIVE_CHARACTERS_MIN = 30          # e5_pipeline.parse_pdf: trang có < 30 ký tự gốc thì OCR
MAX_PDF_PAGES = 500                 # như ResearchAI.read_document
# Đo 24/12/2026 (benchmark_govdoc_ai.py --mode ocr --ignore-ram-guard, trang A4 ở zoom 2):
# mỗi tesseract.exe vie+eng đỉnh ~70 MB, 4 tiến trình ~271 MB. Lấy 150 MB/luồng (dư gấp đôi,
# phòng trang khổ lớn hơn A4) và luôn chừa 1 GB RAM trống cho hệ điều hành và ứng dụng khác.
OCR_MB_PER_WORKER = 150
OCR_RAM_RESERVE_MB = 1024
_patch_lock = threading.Lock()      # chỉ một lượt parse_pdf được thay workflow.ocr_page tại một thời điểm


def workflow_module():
    research_modules()              # đưa scripts/ vào sys.path như ResearchAI
    import workflow
    return workflow


def needs_ocr(page, stripped):
    """Cùng quy tắc với e5_pipeline.parse_pdf (sai lệch chỉ làm OCR thừa hoặc rơi về OCR tuần tự)."""
    blocks = [stripped(b[4]) for b in page.get_text('blocks')
              if len(b) >= 5 and isinstance(b[4], str) and stripped(b[4])]
    return len(' '.join(blocks)) < NATIVE_CHARACTERS_MIN


def render_png(page):
    """Dựng ảnh trang như workflow.ocr_page. Chỉ gọi ở luồng giữ tài liệu (PyMuPDF không an toàn đa luồng)."""
    import pymupdf
    return page.get_pixmap(matrix=pymupdf.Matrix(OCR_ZOOM, OCR_ZOOM), alpha=False).tobytes('png')


def tesseract_png(png):
    """OCR một ảnh PNG; chạy được ở luồng phụ vì pytesseract gọi tesseract.exe riêng."""
    import pytesseract
    from PIL import Image
    with Image.open(BytesIO(png)) as image:
        return pytesseract.image_to_string(image, lang=OCR_LANG, config=OCR_CONFIG)


def available_mb():
    try:
        import psutil
        return psutil.virtual_memory().available / 2**20
    except ImportError:
        return None


class ParallelOCR:
    """OCR nhiều trang cùng lúc, giới hạn chung số tiến trình Tesseract cho toàn ứng dụng."""

    def __init__(self, workers=4):
        self.workers = max(1, int(workers))
        self.slots = threading.BoundedSemaphore(self.workers)
        self.last = {}

    def plan_workers(self, pages):
        """Số luồng thực dùng: không vượt số trang, số CPU và RAM còn trống."""
        workers = min(self.workers, max(1, pages), os.cpu_count() or 1)
        free = available_mb()
        if free is not None:
            workers = max(1, min(workers, int((free - OCR_RAM_RESERVE_MB) // OCR_MB_PER_WORKER)))
        return workers, free

    def _run(self, png):
        with self.slots:
            return tesseract_png(png)

    def ocr_document(self, path):
        """Trả {chỉ số trang (0-based): chữ OCR} cho các trang cần OCR, cùng thống kê."""
        import pymupdf
        started = time.monotonic()
        workflow = workflow_module()
        workflow.configure_tesseract()
        results = {}
        with pymupdf.open(path) as pdf:
            if len(pdf) > MAX_PDF_PAGES:
                raise ValueError('Tài liệu vượt giới hạn 500 trang.')
            targets = [i for i, page in enumerate(pdf) if needs_ocr(page, workflow.stripped)]
            workers, free = self.plan_workers(len(targets))
            if targets:
                with ThreadPoolExecutor(workers, thread_name_prefix='govdoc-ocr') as pool:
                    pending = {}
                    try:
                        for index in targets:
                            # Giữ tối đa 2 ảnh chờ mỗi luồng để văn bản dài không chiếm nhiều RAM.
                            while len(pending) >= 2 * workers:
                                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                                for future in done:
                                    results[pending.pop(future)] = future.result()
                            pending[pool.submit(self._run, render_png(pdf[index]))] = index
                        for future, index in pending.items():
                            results[index] = future.result()
                    except BaseException:
                        # Một trang lỗi: bỏ các trang chưa chạy, không để chúng giữ CPU/RAM rồi mới báo lỗi.
                        for future in pending:
                            future.cancel()
                        raise
            pages = len(pdf)
        self.last = dict(pages=pages, ocr_pages=len(targets), workers=workers,
                         available_mb_before=None if free is None else round(free),
                         seconds=round(time.monotonic() - started, 2))
        return results


class FastResearchAI(ResearchAI):
    """ResearchAI giữ mô hình thường trú; kết quả suy luận giống hệt ResearchAI."""

    def __init__(self, root=ROOT, config=None):
        super().__init__(root, config)
        self.load_lock = threading.Lock()
        self.load_seconds = {}
        self.preload_state = 'idle'
        self.preload_error = ''
        self.ocr = ParallelOCR(self.config.get('ocr_workers', 1))

    def read_document(self, path, ocr=False):
        """PDF cần OCR: OCR song song trước, rồi để e5_pipeline.parse_pdf ghép block như cũ."""
        path = Path(path)
        if not ocr or path.suffix != '.pdf' or self.ocr.workers <= 1:
            return super().read_document(path, ocr)
        cache = self.ocr.ocr_document(path)
        parser, _, _ = research_modules()
        workflow = workflow_module()
        target = str(path.resolve())
        fallbacks = []
        with _patch_lock:
            original = workflow.ocr_page

            def cached_ocr_page(page):
                # Chỉ dùng bộ đệm cho đúng tài liệu này; trang khác hoặc trang thiếu thì OCR như cũ.
                same = page.parent is not None and str(Path(page.parent.name).resolve()) == target
                if same and page.number in cache:
                    return cache[page.number]
                fallbacks.append(page.number)
                return original(page)
            workflow.ocr_page = cached_ocr_page
            try:
                segments, _ = parser.parse_pdf(path, 'OPERATIONAL_SOURCE')
            finally:
                workflow.ocr_page = original
        # fallback_pages > 0: có trang phải OCR tuần tự (bộ đệm thiếu) — chỉ chậm hơn, không sai kết quả.
        # ocr_pages_without_text: trang đã OCR nhưng không ra chữ (thường là trang trắng).
        self.ocr.last.update(fallback_pages=len(fallbacks),
                             ocr_pages_without_text=len(set(cache) - self._used(segments)))
        return [dict(location=s['source_location'], text=s['segment_text'], method=s['source_method']) for s in segments]

    @staticmethod
    def _used(segments):
        return {int(s['source_location'].split('/')[0].split(':')[1]) - 1 for s in segments
                if s['source_method'] == 'ocr'}

    def _load(self, name, factory):
        started = time.monotonic()
        value = factory()
        self.load_seconds[name] = round(time.monotonic() - started, 3)
        return value

    def get_detector(self):
        if self.detector is None:
            with self.load_lock:
                if self.detector is None:
                    path = local_path(self.root, self.config['checkpoint'])
                    threads = self.config.get('threads', 4)
                    try:
                        if self.detector_scope() == GROUPCV_SCOPE:
                            factory = lambda: GroupCVDetector(path, threads, self.config.get('checkpoint_manifest_sha256', ''))
                        else:
                            factory = lambda: PhoBERTDetector(path, threads)
                        self.detector = self._load('detector', factory)
                    except LOAD_ERRORS as exc:
                        raise AIUnavailable('Chưa nạp được checkpoint PhoBERT. Kiểm tra cấu hình, hash và RAM.') from exc
        return self.detector

    def get_extractor(self):
        if self.extractor is None:
            with self.load_lock:
                if self.extractor is None:
                    self.extractor = self._load('extractor', lambda: StructuredExtractor(self.root, self.config['extractor']))
        return self.extractor

    def get_encoder(self):
        if self.encoder is None:
            with self.load_lock:
                if self.encoder is None:
                    try:
                        path = local_path(self.root, self.config['embedding_path'])
                        self.encoder = self._load('encoder', lambda: EmbeddingEncoder(path))
                    except LOAD_ERRORS as exc:
                        raise AIUnavailable('Chưa nạp được mô hình embedding cục bộ. Kiểm tra file và RAM.') from exc
        return self.encoder

    def _route_many(self, tasks, departments, as_of):
        # Encoder đã có sẵn nên ResearchAI._route_many không gỡ detector/bộ trích.
        self.get_encoder()
        return super()._route_many(tasks, departments, as_of)

    def preload(self):
        """Nạp cả ba mô hình; giữ inference_lock để không tranh chấp với yêu cầu đang chạy."""
        self.preload_state = 'loading'
        try:
            with self.inference_lock:
                self.get_detector()
                self.get_extractor()
                self.get_encoder()
            self.preload_state, self.preload_error = 'ready', ''
        except Exception as exc:  # lỗi nạp không được làm dừng server; yêu cầu sau sẽ thử nạp lại
            self.preload_state, self.preload_error = 'error', f'{type(exc).__name__}: {exc}'[:300]
        return self.preload_state

    def start_preload(self):
        thread = threading.Thread(target=self.preload, name='govdoc-model-preload', daemon=True)
        thread.start()
        return thread

    def status(self):
        loaded = dict(detector=self.detector is not None, extractor=self.extractor is not None,
                      encoder=self.encoder is not None)
        return dict(super().status(), keep_models_loaded=True, preload_state=self.preload_state,
                    preload_error=self.preload_error, models_loaded=loaded, load_seconds=dict(self.load_seconds),
                    ocr_workers=self.ocr.workers, last_ocr=dict(self.ocr.last))


def create_research_ai(root=ROOT, config=None):
    """Chọn lớp theo cấu hình: keep_models_loaded=true → FastResearchAI (mặc định của bản thử)."""
    root = Path(root).resolve()
    if config is None:
        config = json.loads((root / 'config/ai_research_runtime.json').read_text(encoding='utf-8'))
    if not config.get('keep_models_loaded', False):
        return ResearchAI(root, config)
    ai = FastResearchAI(root, config)
    if config.get('preload_models', False):
        ai.start_preload()
    return ai
