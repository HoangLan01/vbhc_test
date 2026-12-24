"""Đo thời gian từng khâu của pipeline GovDoc (bản thử nghiệm) trên văn bản TỔNG HỢP.

Không đọc dữ liệu thật, không ghi vào cơ sở dữ liệu của app. Mỗi chế độ chạy trong
một tiến trình riêng để thời gian nạp mô hình và bộ nhớ không ảnh hưởng lẫn nhau.

    .\\.venv\\Scripts\\python.exe scripts\\benchmark_govdoc_ai.py            # so sánh baseline và fast
    .\\.venv\\Scripts\\python.exe scripts\\benchmark_govdoc_ai.py --mode fast --output x.json
    .\\.venv\\Scripts\\python.exe scripts\\benchmark_govdoc_ai.py --mode ocr --pages 8   # OCR 1/2/4 luồng + RAM tesseract

baseline = ResearchAI (gỡ/nạp lại mô hình giữa các khâu, như bản đang chạy);
fast     = FastResearchAI (giữ mô hình trong RAM, nạp sẵn khi khởi động).
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/govdoc/backend'))

AS_OF = '2026-12-15'

# Văn bản hư cấu, mô phỏng cấu trúc công văn/kế hoạch; không lấy từ tài liệu thật.
DOC_A = [
    'ỦY BAN NHÂN DÂN THÀNH PHỐ MẪU',
    'Số: 001/KH-UBND',
    'KẾ HOẠCH Triển khai rà soát cơ sở kinh doanh và vệ sinh môi trường năm 2027',
    'Căn cứ Luật Tổ chức chính quyền địa phương; căn cứ tình hình thực tế tại địa phương.',
    'I. MỤC ĐÍCH, YÊU CẦU',
    'Nâng cao hiệu quả quản lý nhà nước đối với hoạt động kinh doanh trên địa bàn.',
    'II. NHIỆM VỤ CỤ THỂ',
    '1. UBND các phường, xã rà soát, lập danh sách cơ sở kinh doanh chưa có giấy phép, gửi về Phòng Kinh tế trước ngày 15/01/2027.',
    '2. UBND các phường, xã chủ trì kiểm tra công tác thu gom rác thải sinh hoạt tại khu dân cư, báo cáo kết quả hằng tháng.',
    '3. Sở Công Thương tổng hợp kết quả rà soát của các địa phương, báo cáo UBND thành phố chậm nhất ngày 30/01/2027.',
    '4. UBND các phường, xã tuyên truyền, vận động người dân thực hiện phân loại rác tại nguồn.',
    '5. Công an thành phố phối hợp kiểm tra các cơ sở có dấu hiệu vi phạm về phòng cháy, chữa cháy.',
    '6. UBND các phường, xã cập nhật dữ liệu hộ kinh doanh lên hệ thống thông tin trước ngày 28/02/2027.',
    '7. Đề nghị UBND các phường, xã bố trí kinh phí thực hiện từ nguồn ngân sách địa phương.',
    'III. TỔ CHỨC THỰC HIỆN',
    'Năm 2026, các địa phương đã hoàn thành việc rà soát 1.200 cơ sở kinh doanh.',
    'UBND các phường, xã báo cáo kết quả thực hiện Kế hoạch này về UBND thành phố qua Phòng Kinh tế trước ngày 25/12/2027.',
    'Trong quá trình thực hiện, nếu có vướng mắc, phản ánh về Phòng Kinh tế để tổng hợp.',
    'Nơi nhận: Như trên; Lưu: VT.',
    'TM. ỦY BAN NHÂN DÂN KT. CHỦ TỊCH PHÓ CHỦ TỊCH',
]
DOC_B = [
    'ỦY BAN NHÂN DÂN THÀNH PHỐ MẪU',
    'Số: 002/UBND-VP',
    'V/v triển khai công tác chuẩn bị Tết Nguyên đán năm 2027',
    'Thực hiện chỉ đạo của cấp trên về công tác chuẩn bị Tết, UBND thành phố đề nghị:',
    '1. UBND các phường, xã tổ chức thăm hỏi, tặng quà gia đình chính sách, hộ nghèo trên địa bàn.',
    '2. UBND các phường, xã kiểm tra an toàn thực phẩm tại các chợ, báo cáo trước ngày 20/01/2027.',
    '3. UBND các phường, xã xây dựng phương án bảo đảm trật tự, an toàn giao thông dịp Tết.',
    '4. Phòng Văn hóa – Xã hội hướng dẫn các địa phương tổ chức hoạt động văn hóa, thể thao mừng Xuân.',
    '5. UBND các phường, xã phân công lãnh đạo trực Tết, gửi lịch trực về Văn phòng trước ngày 25/01/2027.',
    'Năm trước, thành phố đã tổ chức thành công nhiều hoạt động mừng Xuân.',
    'Yêu cầu các đơn vị nghiêm túc triển khai thực hiện.',
    'Nơi nhận: Như trên; Lưu: VT, VP.',
]


def blocks(lines):
    return [dict(location=f'page:1/block:{i}', text=t, method='native') for i, t in enumerate(lines, 1)]


def departments():
    catalog = json.loads((ROOT / 'config/units.json').read_text(encoding='utf-8'))
    return [dict(id=i, code=u['unit_id'], name=u.get('unit_name', u['unit_id']), active=1, authority='benchmark',
                 valid_from='2000-01-01', valid_to='', functions='') for i, u in enumerate(catalog['units'], 1)]


def fingerprint(analysis, routes):
    """Chỉ lấy phần do mô hình quyết định; bỏ thời gian chạy và trạng thái nạp."""
    meta = analysis['metadata']
    core = dict(tasks=analysis['tasks'], predictions=meta.get('predictions'), units=meta.get('prediction_units'),
                routes=[{k: v for k, v in r.items()} for r in routes])
    text = json.dumps(core, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def rss_mb():
    try:
        import psutil
        return round(psutil.Process().memory_info().rss / 2**20)
    except ImportError:
        return None


def run_mode(mode):
    config = json.loads((ROOT / 'config/ai_research_runtime.json').read_text(encoding='utf-8'))
    out = dict(mode=mode, steps=[], fingerprints=[])
    started = time.monotonic()
    if mode == 'fast':
        from fast_runtime import FastResearchAI
        ai = FastResearchAI(ROOT, config)
        t = time.monotonic()
        state = ai.preload()
        out['preload_seconds'] = round(time.monotonic() - t, 2)
        out['preload_state'] = state
        out['load_seconds'] = dict(ai.load_seconds)
    else:
        from research_runtime import ResearchAI
        ai = ResearchAI(ROOT, config)
    out['rss_after_start_mb'] = rss_mb()
    deps = departments()
    for name, lines in (('doc_A', DOC_A), ('doc_B', DOC_B), ('doc_A_again', DOC_A)):
        phases = {}
        last = [time.monotonic(), None]

        def progress(phase, done, total):
            now = time.monotonic()
            if last[1] is not None:
                phases[last[1]] = phases.get(last[1], 0) + now - last[0]
            last[0], last[1] = now, phase

        t = time.monotonic()
        analysis = ai.analyze_document(blocks(lines), 'BENCHMARK_SYNTHETIC', progress)
        t_analyze = time.monotonic() - t
        if last[1] is not None:
            phases[last[1]] = phases.get(last[1], 0) + time.monotonic() - last[0]
        t = time.monotonic()
        routes = ai.route_many(analysis['tasks'], deps, AS_OF)
        t_route = time.monotonic() - t
        out['steps'].append(dict(document=name, blocks=len(lines), tasks=len(analysis['tasks']),
                                 analyze_seconds=round(t_analyze, 2), route_seconds=round(t_route, 2),
                                 total_seconds=round(t_analyze + t_route, 2),
                                 phases={k: round(v, 2) for k, v in phases.items()}))
        out['fingerprints'].append(fingerprint(analysis, routes))
    out['rss_end_mb'] = rss_mb()
    out['wall_seconds'] = round(time.monotonic() - started, 2)
    return out


def scanned_pdf(path, pages):
    """PDF chỉ gồm ảnh (mô phỏng bản scan) chứa DOC_A/DOC_B hư cấu, khổ A4 ở 200 dpi."""
    import textwrap
    import pymupdf
    from PIL import Image, ImageDraw, ImageFont
    font_file = Path(r'C:\Windows\Fonts\times.ttf')
    font = ImageFont.truetype(str(font_file), 34) if font_file.exists() else ImageFont.load_default()
    doc = pymupdf.open()
    for number in range(1, pages + 1):
        image = Image.new('L', (1654, 2339), 255)
        draw = ImageDraw.Draw(image)
        y = 150
        for line in [f'Trang {number}'] + (DOC_A if number % 2 else DOC_B):
            for part in textwrap.wrap(line, 70):
                draw.text((150, y), part, fill=0, font=font)
                y += 52
            y += 14
        png = Path(path).with_suffix(f'.{number}.png')
        image.save(png)
        doc.new_page(width=595, height=842).insert_image(pymupdf.Rect(0, 0, 595, 842), filename=str(png))
        png.unlink()
    doc.save(path)


class TesseractSampler:
    """Lấy mẫu RAM (RSS) của các tiến trình tesseract con, 20 lần/giây, giữ giá trị đỉnh."""

    def __init__(self):
        import threading
        self.peak_total_mb = self.peak_single_mb = self.peak_count = 0
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def loop(self):
        import psutil
        me = psutil.Process()
        while not self.stop.is_set():
            sizes = []
            for child in me.children(recursive=True):
                try:
                    if 'tesseract' in child.name().lower():
                        sizes.append(child.memory_info().rss / 2**20)
                except psutil.Error:
                    pass
            if sizes:
                self.peak_total_mb = max(self.peak_total_mb, round(sum(sizes)))
                self.peak_single_mb = max(self.peak_single_mb, round(max(sizes)))
                self.peak_count = max(self.peak_count, len(sizes))
            self.stop.wait(.05)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()


def run_ocr(workers, pages, ignore_ram_guard=False):
    """Đọc PDF scan tổng hợp; workers=1 là đường cũ (ResearchAI), >1 là FastResearchAI song song.

    ignore_ram_guard chỉ dùng để ĐO RAM thật của N tiến trình tesseract; app luôn giữ bộ chặn.
    """
    import psutil
    config = json.loads((ROOT / 'config/ai_research_runtime.json').read_text(encoding='utf-8'))
    config['ocr_workers'] = workers
    if workers > 1:
        import fast_runtime
        from fast_runtime import FastResearchAI as Reader
        if ignore_ram_guard:
            fast_runtime.available_mb = lambda: None
    else:
        from research_runtime import ResearchAI as Reader
    ai = Reader(ROOT, config)          # chỉ đọc văn bản, không nạp mô hình
    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / 'scan_synthetic.pdf'
        scanned_pdf(pdf, pages)
        free_before = round(psutil.virtual_memory().available / 2**20)
        with TesseractSampler() as sampler:
            t = time.monotonic()
            result = ai.read_document(pdf, ocr=True)
            seconds = time.monotonic() - t
    text = json.dumps(result, ensure_ascii=False, sort_keys=True)
    return dict(workers=workers, pages=pages, seconds=round(seconds, 2), blocks=len(result),
                sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(), free_ram_before_mb=free_before,
                python_rss_mb=rss_mb(), tesseract_peak_total_mb=sampler.peak_total_mb,
                tesseract_peak_single_mb=sampler.peak_single_mb, tesseract_peak_processes=sampler.peak_count,
                last_ocr=getattr(getattr(ai, 'ocr', None), 'last', None))


def compare_ocr(pages, workers_list, ignore_ram_guard=False):
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        for workers in workers_list:
            path = Path(tmp) / f'ocr_{workers}.json'
            subprocess.run([sys.executable, '-X', 'utf8', __file__, '--mode', 'ocr-one', '--ocr-workers', str(workers),
                            '--pages', str(pages), '--output', str(path)]
                           + (['--ignore-ram-guard'] if ignore_ram_guard else []), check=True, cwd=ROOT)
            results[workers] = json.loads(path.read_text(encoding='utf-8'))
    base = results[workers_list[0]]
    same = all(r['sha256'] == base['sha256'] for r in results.values())
    print(f'\n=== OCR PDF scan tổng hợp {pages} trang ===')
    print(f"{'luồng':>5s} {'giây':>7s} {'nhanh hơn':>9s} {'tesseract đỉnh':>15s} {'1 tiến trình':>13s} {'số tt':>6s} {'RAM trống trước':>16s}")
    for workers, r in results.items():
        print(f"{workers:5d} {r['seconds']:7.2f} {base['seconds'] / r['seconds']:8.1f}x "
              f"{r['tesseract_peak_total_mb']:12d} MB {r['tesseract_peak_single_mb']:10d} MB "
              f"{r['tesseract_peak_processes']:6d} {r['free_ram_before_mb']:13d} MB")
    print('Chữ đọc ra giống hệt đường cũ (1 luồng):', same)
    return results, same


def compare():
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        for mode in ('baseline', 'fast'):
            path = Path(tmp) / f'{mode}.json'
            subprocess.run([sys.executable, '-X', 'utf8', __file__, '--mode', mode, '--output', str(path)],
                           check=True, cwd=ROOT)
            results[mode] = json.loads(path.read_text(encoding='utf-8'))
    same = results['baseline']['fingerprints'] == results['fast']['fingerprints']
    print('\n=== Thời gian (giây) trên văn bản tổng hợp ===')
    if 'preload_seconds' in results['fast']:
        print(f"fast: nạp sẵn khi khởi động {results['fast']['preload_seconds']} s {results['fast']['load_seconds']}")
    print(f"{'văn bản':12s} {'nhiệm vụ':>8s} {'baseline':>10s} {'fast':>8s}")
    for b, f in zip(results['baseline']['steps'], results['fast']['steps']):
        print(f"{b['document']:12s} {b['tasks']:8d} {b['total_seconds']:10.2f} {f['total_seconds']:8.2f}")
    for mode in ('baseline', 'fast'):
        print(f'-- {mode}: RAM sau khởi động {results[mode]["rss_after_start_mb"]} MB, cuối {results[mode]["rss_end_mb"]} MB')
        for s in results[mode]['steps']:
            print(f"   {s['document']:12s} analyze {s['analyze_seconds']:6.2f}  route {s['route_seconds']:6.2f}  {s['phases']}")
    print('Kết quả hai chế độ giống hệt nhau:', same)
    return results, same


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--mode', choices=['baseline', 'fast', 'compare', 'ocr', 'ocr-one'], default='compare')
    ap.add_argument('--output')
    ap.add_argument('--pages', type=int, default=8, help='số trang PDF scan tổng hợp (chế độ ocr)')
    ap.add_argument('--ocr-workers', type=int, default=4)
    ap.add_argument('--ignore-ram-guard', action='store_true',
                    help='chỉ để đo: bỏ bộ chặn RAM để thấy RAM thật của N tiến trình tesseract')
    a = ap.parse_args(argv)
    if a.mode == 'ocr':
        workers = sorted({1, 2, a.ocr_workers})
        results, same = compare_ocr(a.pages, workers, a.ignore_ram_guard)
        if a.output:
            Path(a.output).write_text(json.dumps(dict(results=results, identical_outputs=same), ensure_ascii=False, indent=2),
                                      encoding='utf-8')
        return 0 if same else 1
    if a.mode == 'ocr-one':
        Path(a.output).write_text(json.dumps(run_ocr(a.ocr_workers, a.pages, a.ignore_ram_guard), ensure_ascii=False, indent=2),
                                  encoding='utf-8')
        return 0
    if a.mode == 'compare':
        results, same = compare()
        if a.output:
            Path(a.output).write_text(json.dumps(dict(results, identical_outputs=same), ensure_ascii=False, indent=2), encoding='utf-8')
        return 0 if same else 1
    result = run_mode(a.mode)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if a.output:
        Path(a.output).write_text(text, encoding='utf-8')
    else:
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
