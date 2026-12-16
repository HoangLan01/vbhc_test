"""Đối soát annotation units A/B; quyết định draft riêng, giữ nguyên nguồn."""

import argparse
import copy
import json
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import adjudicate_pilot as storage


KEY = 'annotation_unit_id'
FIELDS = ['task_present', 'commune_relevance']
IDENTITY = ['document_id', KEY, 'source_locations', 'member_segment_ids', 'unit_text']
COLUMNS = [KEY, 'document_id', 'label_a_task', 'label_a_commune',
           'label_b_task', 'label_b_commune', 'conflict_fields',
           'resolved_task_present', 'resolved_commune_relevance',
           'adjudicator_id', 'rationale', 'updated_utc', 'research_status']


def compare(a, b, context):
    for name, rows in [('A', a), ('B', b), ('context', context)]:
        storage.validate_unique(rows, KEY, name)
    by_b = {r[KEY]: r for r in b}
    by_context = {r[KEY]: r for r in context}
    if set(by_b) != {r[KEY] for r in a}:
        raise ValueError('A/B khác tập annotation_unit_id.')
    conflicts, metrics = [], []
    for row in a:
        other = by_b[row[KEY]]
        source = by_context.get(row[KEY])
        if source is None or any(row[f] != other[f] or row[f] != source[f] for f in IDENTITY):
            raise ValueError(f'Nguồn unit không khớp: {row[KEY]}')
        for item in (row, other):
            if (item['task_present'], item['commune_relevance']) not in {('0', '0'), ('1', '0'), ('1', '1')}:
                raise ValueError('A/B còn nhãn thiếu hoặc không hợp lệ.')
        different = [f for f in FIELDS if row[f] != other[f]]
        if different or row.get('notes', '').strip() or other.get('notes', '').strip():
            conflicts.append(dict(zip(COLUMNS, [
                row[KEY], row['document_id'], row[FIELDS[0]], row[FIELDS[1]],
                other[FIELDS[0]], other[FIELDS[1]], ';'.join(different),
                '', '', '', '', '', 'BATCH_ADJUDICATION_DRAFT_NOT_GOLD',
            ])))
    for field in FIELDS:
        n = len(a)
        if not n:
            raise ValueError('Batch rỗng.')
        agreement = sum(r[field] == by_b[r[KEY]][field] for r in a) / n
        pa = sum(r[field] == '1' for r in a) / n
        pb = sum(r[field] == '1' for r in b) / n
        chance = pa * pb + (1-pa) * (1-pb)
        metrics.append(dict(field=field, n=n, agreement=agreement,
                            kappa=(agreement-chance)/(1-chance) if chance != 1 else '',
                            research_status='INDEPENDENT_ANNOTATION_QC'))
    return conflicts, metrics


def resolve(row, task, commune, reviewer, rationale):
    if (task, commune) not in {('0', '0'), ('1', '0'), ('1', '1')}:
        raise ValueError('Tổ hợp nhãn không hợp lệ.')
    if not reviewer.strip() or not rationale.strip():
        raise ValueError('Cần mã người đối soát và lý do trước khi lưu.')
    row.update(resolved_task_present=task, resolved_commune_relevance=commune,
               adjudicator_id=reviewer.strip(), rationale=rationale.strip(),
               updated_utc=datetime.now(timezone.utc).isoformat())


def review_paths(root, batch=None):
    """Tách đầu ra lô refresh khỏi batch gold cũ, không thay định danh unit."""
    root = Path(root).resolve()
    if batch is None:
        paths = {name: root / path for name, path in {
            'a': 'data/annotations/gold_batch_01_annotatorA.csv',
            'b': 'data/annotations/gold_batch_01_annotatorB.csv',
            'context': 'data/annotations/annotation_unit_proposals.csv',
        }.items()}
        return paths, root / 'data/annotations/gold_batch_01_adjudication.csv', root / 'results/metrics/gold_batch_01_annotation_qc.csv'
    batch = (root / batch).resolve()
    if not batch.is_relative_to(root / 'data/annotations/research_refresh'):
        raise ValueError('Lô refresh phải nằm trong data/annotations/research_refresh.')
    paths = {key: batch / name for key, name in {
        'a': 'train_refresh_annotatorA.csv', 'b': 'train_refresh_annotatorB.csv',
        'context': 'train_context_units.csv',
    }.items()}
    return paths, batch / 'train_refresh_adjudication.csv', batch / 'train_refresh_annotation_qc.csv'


def validate_refresh_sources(root, batch, a, b):
    """Chỉ đối soát unit đã chọn cho TRAIN, giữ riêng toàn bộ holdout."""
    root, batch = Path(root).resolve(), Path(batch).resolve()
    reservation = json.loads((root / 'data/splits/research_refresh_holdout_reservation.json').read_text(encoding='utf-8'))
    if (root / reservation['batch']).resolve() != batch:
        raise ValueError('Lô refresh không khớp reservation hiện hành.')
    reserved = {r['document_id'] for r in reservation['reserved_documents']}
    split = {r['document_id']: r['split'] for r in storage.read_csv_rows(root / 'data/splits/batch_01_unit_split.csv')[1]}
    original = storage.read_csv_rows(batch / 'train_review_A.csv')[1]
    by_original = {r[KEY]: r for r in original}
    for rows in [a, b]:
        if {r[KEY] for r in rows} != set(by_original):
            raise ValueError('Biểu làm việc khác tập unit TRAIN đã chuẩn bị.')
        for row in rows:
            if row['document_id'] in reserved or split.get(row['document_id']) != 'train':
                raise ValueError('Lô đối soát chứa tài liệu ngoài TRAIN cũ hoặc thuộc holdout.')
            if any(row[f] != by_original[row[KEY]][f] for f in IDENTITY):
                raise ValueError('Identity/text/mapping khác snapshot TRAIN ban đầu.')
            if not row.get('annotator_id', '').strip():
                raise ValueError('Biểu TRAIN còn thiếu mã người gán.')
    if {r['annotator_id'] for r in a} & {r['annotator_id'] for r in b}:
        raise ValueError('Hai biểu dùng trùng mã người gán; cần xác minh độc lập trước khi QC.')


def validate_saved_queue(rows, expected):
    """Chặn đọc nhầm hàng đợi khác hoặc ghi đè quyết định không cùng nguồn."""
    storage.validate_unique(rows, KEY, 'adjudication')
    source = {r[KEY]: r for r in expected}
    if {r[KEY] for r in rows} != set(source):
        raise ValueError('Hàng đợi không khớp tập bất đồng/ghi chú của A/B.')
    for row in rows:
        if any(row.get(k, '') != source[row[KEY]][k] for k in COLUMNS[:7]):
            raise ValueError('Identity hoặc nhãn A/B trong hàng đợi đã đổi.')
        labels = (row['resolved_task_present'], row['resolved_commune_relevance'])
        if labels != ('', '') and (labels not in {('0', '0'), ('1', '0'), ('1', '1')}
                                  or not row['adjudicator_id'].strip() or not row['rationale'].strip()):
            raise ValueError('Quyết định đã lưu thiếu nhãn, người duyệt hoặc lý do.')


def build_review_candidate(a, b, context, decisions):
    """Tổng hợp nhãn người đã đối soát thành bản chờ nghiệm thu, chưa approved."""
    expected, _ = compare(a, b, context)
    validate_saved_queue(decisions, expected)
    by_b = {r[KEY]: r for r in b}
    by_decision = {r[KEY]: r for r in decisions}
    result = []
    for source in a:
        row = {key: source[key] for key in IDENTITY}
        decision = by_decision.get(source[KEY])
        if decision is not None:
            if not decision['updated_utc'].strip():
                raise ValueError('Chưa đủ thời gian chốt quyết định để tổng hợp nhãn.')
            datetime.fromisoformat(decision['updated_utc'])
            resolve(dict(decision), decision['resolved_task_present'], decision['resolved_commune_relevance'],
                    decision['adjudicator_id'], decision['rationale'])
            task, commune = decision['resolved_task_present'], decision['resolved_commune_relevance']
            origin, reviewer = 'human_adjudication', decision['adjudicator_id']
            reviewed_at = decision['updated_utc']
        else:
            task, commune = source['task_present'], source['commune_relevance']
            origin, reviewer, reviewed_at = 'independent_AB_agreement', '', ''
        row.update(task_present=task, commune_relevance=commune, label_origin=origin,
                   annotator_a_id=source['annotator_id'], annotator_b_id=by_b[source[KEY]]['annotator_id'],
                   adjudicator_id=reviewer, reviewed_at_utc=reviewed_at,
                   label_status='reviewed_draft',
                   research_status='HUMAN_REVIEWED_TRAIN_CANDIDATE_NOT_APPROVED')
        result.append(row)
    return result


def export_review_candidate(root, batch_dir, a, b, context, decisions, protected_paths,
                            expected_source_hashes, expected_decision_hash):
    """Lưu bảng nghiệm thu dẫn xuất riêng; không thay gold hoặc mở quyền huấn luyện."""
    root, batch_dir = Path(root).resolve(), Path(batch_dir).resolve()
    validate_refresh_sources(root, batch_dir, a, b)
    rows = build_review_candidate(a, b, context, decisions)
    output = batch_dir / 'train_refresh_reviewed_candidate.csv'
    manifest = output.with_suffix('.manifest.json')
    sources = dict(protected_paths, decisions=batch_dir / 'train_refresh_adjudication.csv',
                   qc=batch_dir / 'train_refresh_annotation_qc.csv',
                   adjudication_manifest=batch_dir / 'train_refresh_adjudication.manifest.json')
    hashes = {k: storage.sha256(p) for k, p in sources.items()}
    if any(hashes[k] != value for k, value in expected_source_hashes.items()) or hashes['decisions'] != expected_decision_hash:
        raise ValueError('Nguồn vừa đổi so với bản đã đọc; chạy lại kiểm tra trước khi xuất.')
    summary = dict(unit_count=len(rows), document_count=len({r['document_id'] for r in rows}),
                   label_counts=dict(Counter(r['task_present'] + '/' + r['commune_relevance'] for r in rows)),
                   label_origins=dict(Counter(r['label_origin'] for r in rows)),
                   approved=False, training_permitted=False,
                   research_status='HUMAN_REVIEWED_TRAIN_CANDIDATE_NOT_APPROVED')
    if output.exists() or manifest.exists():
        if not output.is_file() or not manifest.is_file():
            raise ValueError('Bản nghiệm thu chưa đủ CSV/manifest; giữ nguyên để kiểm tra riêng.')
        recorded = json.loads(manifest.read_text(encoding='utf-8'))
        if recorded['source_hashes'] != hashes or recorded['candidate_sha256'] != storage.sha256(output):
            raise ValueError('Bản nghiệm thu hoặc nguồn đã đổi; không ghi đè.')
        return output, summary
    lock = storage.acquire_lock(output)
    try:
        if output.exists() or manifest.exists():
            raise ValueError('Bản nghiệm thu vừa được tạo ở nơi khác; chạy lại để đọc.')
        if hashes != {k: storage.sha256(p) for k, p in sources.items()}:
            raise ValueError('Nguồn đã đổi trong lúc tổng hợp; không xuất bản nghiệm thu.')
        storage.write_csv_atomic(output, list(rows[0]), rows)
        storage.write_json_atomic(manifest, dict(summary,
            source_paths={k: str(p.relative_to(root)) for k, p in sources.items()}, source_hashes=hashes,
            candidate_sha256=storage.sha256(output), code_sha256=storage.sha256(Path(__file__)),
            prepared_at_utc=datetime.now(timezone.utc).isoformat()))
    finally:
        storage.release_lock(lock)
    return output, summary


def main():
    for stream in [storage.sys.stdout, storage.sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--export-review', action='store_true', help='Xuất bản tổng hợp TRAIN chờ nghiệm thu; chưa approved.')
    parser.add_argument('--adjudicator-id', default='ADJ02')
    parser.add_argument('--batch', type=Path, help='Lô TRAIN refresh; bỏ trống để dùng batch 01 cũ.')
    args = parser.parse_args()
    if args.export_review and args.batch is None:
        parser.error('--export-review cần --batch để giữ riêng TRAIN refresh.')
    root = storage.ROOT
    paths, output, qc = review_paths(root, args.batch)
    protected_paths = dict(paths)
    if args.batch is not None:
        protected_paths.update(original_train=output.parent / 'train_review_A.csv',
                               old_split=root / 'data/splits/batch_01_unit_split.csv',
                               reservation=root / 'data/splits/research_refresh_holdout_reservation.json')
    hashes = {name: storage.sha256(p) for name, p in protected_paths.items()}
    a, b, context = [storage.read_csv_rows(p)[1] for p in paths.values()]
    if args.batch is not None:
        validate_refresh_sources(root, output.parent, a, b)
    queue, metrics = compare(a, b, context)
    manifest = output.with_suffix('.manifest.json')
    if hashes != {name: storage.sha256(p) for name, p in protected_paths.items()}:
        raise ValueError('Nguồn A/B/context đã đổi trong lúc đọc; chạy lại QC.')
    if output.exists():
        recorded = json.loads(manifest.read_text(encoding='utf-8'))
        if recorded['source_hashes'] != hashes:
            raise ValueError('Nguồn thay đổi sau khi khóa đối soát; cần kiểm tra riêng.')
        loaded_decision_hash = storage.sha256(output)
        rows = storage.read_csv_rows(output)[1]
        if loaded_decision_hash != storage.sha256(output):
            raise ValueError('Quyết định đã đổi trong lúc đọc; mở lại để kiểm tra.')
        validate_saved_queue(rows, queue)
    else:
        if manifest.exists() or qc.exists():
            raise ValueError('Đầu ra QC/manifest đã có; dừng để bảo toàn kết quả.')
        if not args.check:
            preparation_lock = storage.acquire_lock(output)
            try:
                if any(p.exists() for p in [output, manifest, qc]):
                    raise ValueError('Đầu ra vừa được tạo ở nơi khác; mở lại để tiếp tục.')
                storage.write_csv_atomic(qc, list(metrics[0]), metrics)
                storage.write_json_atomic(manifest, dict(source_hashes=hashes,
                                                        source_paths={k: str(p.relative_to(root)) for k, p in protected_paths.items()},
                                                        code_sha256=storage.sha256(Path(__file__)), queue_size=len(queue),
                                                        unit_identity=KEY, research_status='DRAFT_NOT_GOLD'))
                storage.write_csv_atomic(output, COLUMNS, queue)
            finally:
                storage.release_lock(preparation_lock)
        rows = queue
        loaded_decision_hash = storage.sha256(output) if output.exists() else None
    completed = sum(bool(r['adjudicator_id'] and r['rationale'] and r['resolved_task_present']) for r in rows)
    print(f'Batch={len(a)}; bất đồng={sum(bool(r["conflict_fields"]) for r in queue)}; '
          f'hàng đợi gồm cả ghi chú={len(rows)}; đã đối soát={completed}.')
    if args.export_review:
        path, summary = export_review_candidate(root, output.parent, a, b, context, rows, protected_paths,
                                              hashes, loaded_decision_hash)
        print(json.dumps(dict(output=str(path.relative_to(root)), **summary), ensure_ascii=True, indent=2))
        return
    if args.prepare or args.check:
        return
    if not rows:
        print('Không có hàng cần đối soát. Chưa tự phê duyệt gold.')
        return
    import tkinter as tk
    from tkinter import messagebox
    from tkinter.scrolledtext import ScrolledText
    lock = storage.acquire_lock(output)
    try:
        expected_output_hash = [storage.sha256(output)]
        backups = root / 'evidence/adjudication_backups'
        backups.mkdir(parents=True, exist_ok=True)
        shutil.copy2(output, backups / f'{output.stem}_{datetime.now(timezone.utc):%Y%m%d_%H%M%S_%f}.csv')
        app = tk.Tk()
        title = 'Đối soát TRAIN bổ sung' if args.batch is not None else 'Đối soát batch 01'
        app.title(title + ' — F5/F6/F7, cần lý do')
        app.geometry('1100x850')
        text = ScrolledText(app, wrap='word', height=30)
        text.pack(fill='both', expand=True)
        tk.Label(app, text='Lý do chốt nhãn (bắt buộc):').pack()
        reason = ScrolledText(app, height=4)
        reason.pack(fill='x')
        full_context = tk.BooleanVar(value=False)
        index = [next((i for i, r in enumerate(rows) if not r['adjudicator_id']), 0)]
        by_a = {r[KEY]: r for r in a}
        by_b = {r[KEY]: r for r in b}
        def show():
            if not rows:
                app.destroy()
                return
            row = rows[index[0]]
            document = [r for r in context if r['document_id'] == row['document_id']]
            position = next(i for i, r in enumerate(document) if r[KEY] == row[KEY])
            current = by_a[row[KEY]]
            text.configure(state='normal')
            text.delete('1.0', 'end')
            done = sum(bool(r['adjudicator_id'] and r['rationale'] and r['resolved_task_present']) for r in rows)
            text.insert('end', f'{index[0]+1}/{len(rows)} | Đã chốt {done}/{len(rows)} | {row[KEY]}\n'
                        f'A: {row["label_a_task"]}/{row["label_a_commune"]} | '
                        f'B: {row["label_b_task"]}/{row["label_b_commune"]}\n'
                        f'Ghi chú A: {current.get("notes", "")}\n'
                        f'Ghi chú B: {by_b[row[KEY]].get("notes", "")}\n\n')
            visible = document if full_context.get() else document[max(0, position-3):position+4]
            current_start = None
            for unit in visible:
                marker = '>>> UNIT ĐANG ĐỐI SOÁT' if unit[KEY] == row[KEY] else 'Ngữ cảnh'
                if unit[KEY] == row[KEY]:
                    current_start = text.index('end-1c')
                text.insert('end', f'{marker} | {unit["source_locations"]}\n{unit["unit_text"]}\n\n')
            text.configure(state='disabled')
            if full_context.get() and current_start:
                text.see(current_start)
            reason.delete('1.0', 'end')
            reason.insert('end', row['rationale'])
        def save(task, commune):
            try:
                if storage.sha256(output) != expected_output_hash[0]:
                    raise ValueError('Hàng đợi đã sửa ở nơi khác. Đóng/mở lại, không ghi đè.')
                if hashes != {name: storage.sha256(p) for name, p in protected_paths.items()}:
                    raise ValueError('A/B/context đã đổi; cần QC lại trước khi lưu.')
                row = copy.deepcopy(rows[index[0]])
                resolve(row, task, commune, args.adjudicator_id, reason.get('1.0', 'end').strip())
                backup = backups / f'{output.stem}_{datetime.now(timezone.utc):%Y%m%d_%H%M%S_%f}.csv'
                shutil.copy2(output, backup)
                if storage.sha256(backup) != expected_output_hash[0]:
                    raise ValueError('Backup không khớp hàng đợi trước khi lưu.')
                rows[index[0]] = row
                storage.write_csv_atomic(output, COLUMNS, rows)
                expected_output_hash[0] = storage.sha256(output)
                storage.append_audit_event(output.with_suffix('.audit.jsonl'), {
                    'event_type': 'batch_adjudication.saved', KEY: row[KEY],
                    'utc': row['updated_utc'], 'adjudicator_id': args.adjudicator_id,
                    'resolved_task_present': task, 'resolved_commune_relevance': commune,
                    'output_sha256': storage.sha256(output),
                })
                if index[0]+1 < len(rows):
                    index[0] += 1
                    show()
                else:
                    messagebox.showinfo('Đã lưu', 'Đã đến cuối hàng đợi; kết quả vẫn là draft.')
            except ValueError as exc:
                messagebox.showerror('Chưa lưu', str(exc))
        def move(delta):
            if reason.get('1.0', 'end').strip() != rows[index[0]]['rationale'].strip():
                if not messagebox.askyesno('Lý do chưa lưu', 'Bỏ thay đổi lý do chưa lưu để chuyển unit?'):
                    return
            index[0] = max(0, min(len(rows)-1, index[0]+delta))
            show()
        def toggle_context():
            draft = reason.get('1.0', 'end')
            show()
            reason.delete('1.0', 'end')
            reason.insert('1.0', draft.rstrip('\n'))
        def close():
            if reason.get('1.0', 'end').strip() != rows[index[0]]['rationale'].strip():
                if not messagebox.askyesno('Lý do chưa lưu', 'Đóng và bỏ thay đổi lý do chưa lưu?'):
                    return
            app.destroy()
        app.protocol('WM_DELETE_WINDOW', close)
        tk.Checkbutton(app, text='Toàn văn cùng tài liệu', variable=full_context,
                       command=toggle_context).pack(side='left')
        for key, labels in [('F5', ('0', '0')), ('F6', ('1', '0')), ('F7', ('1', '1'))]:
            app.bind(f'<{key}>', lambda event, pair=labels: save(*pair))
            tk.Button(app, text=f'{key}: {labels[0]}/{labels[1]} — lưu',
                      command=lambda pair=labels: save(*pair)).pack(side='left')
        tk.Button(app, text='Trước', command=lambda: move(-1)).pack(side='left')
        tk.Button(app, text='Để sau / Tiếp', command=lambda: move(1)).pack(side='left')
        show()
        app.mainloop()
    finally:
        storage.release_lock(lock)


if __name__ == '__main__':
    main()
