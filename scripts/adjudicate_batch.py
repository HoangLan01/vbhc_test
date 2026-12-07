"""Đối soát annotation units A/B; quyết định draft riêng, giữ nguyên nguồn."""

import argparse
import json
import shutil
from collections import Counter
from datetime import datetime, timezone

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


def main():
    storage.sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--adjudicator-id', default='ADJ02')
    args = parser.parse_args()
    root = storage.ROOT
    paths = {name: root / path for name, path in {
        'a': 'data/annotations/gold_batch_01_annotatorA.csv',
        'b': 'data/annotations/gold_batch_01_annotatorB.csv',
        'context': 'data/annotations/annotation_unit_proposals.csv',
    }.items()}
    a, b, context = [storage.read_csv_rows(p)[1] for p in paths.values()]
    queue, metrics = compare(a, b, context)
    output = root / 'data/annotations/gold_batch_01_adjudication.csv'
    manifest = output.with_suffix('.manifest.json')
    qc = root / 'results/metrics/gold_batch_01_annotation_qc.csv'
    hashes = {name: storage.sha256(p) for name, p in paths.items()}
    if output.exists():
        recorded = json.loads(manifest.read_text(encoding='utf-8'))
        if recorded['source_hashes'] != hashes:
            raise ValueError('Nguồn thay đổi sau khi khóa đối soát; cần kiểm tra riêng.')
        rows = storage.read_csv_rows(output)[1]
    else:
        if manifest.exists() or qc.exists():
            raise ValueError('Đầu ra QC/manifest đã có; dừng để bảo toàn kết quả.')
        storage.write_csv_atomic(qc, list(metrics[0]), metrics)
        storage.write_json_atomic(manifest, dict(source_hashes=hashes, queue_size=len(queue),
                                                unit_identity=KEY, research_status='DRAFT_NOT_GOLD'))
        storage.write_csv_atomic(output, COLUMNS, queue)
        rows = queue
    completed = sum(bool(r['adjudicator_id'] and r['rationale'] and r['resolved_task_present']) for r in rows)
    print(f'Batch={len(a)}; bất đồng={sum(bool(r["conflict_fields"]) for r in queue)}; '
          f'hàng đợi gồm cả ghi chú={len(rows)}; đã đối soát={completed}.')
    if args.prepare or args.check:
        return
    import tkinter as tk
    from tkinter import messagebox
    from tkinter.scrolledtext import ScrolledText
    lock = storage.acquire_lock(output)
    try:
        backups = root / 'evidence/adjudication_backups'
        backups.mkdir(parents=True, exist_ok=True)
        shutil.copy2(output, backups / f'{output.stem}_{datetime.now(timezone.utc):%Y%m%d_%H%M%S_%f}.csv')
        app = tk.Tk()
        app.title('Đối soát batch 01 — F5/F6/F7, cần lý do')
        app.geometry('1100x850')
        text = ScrolledText(app, wrap='word', height=30)
        text.pack(fill='both', expand=True)
        tk.Label(app, text='Lý do chốt nhãn (bắt buộc):').pack()
        reason = ScrolledText(app, height=4)
        reason.pack(fill='x')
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
            text.insert('end', f'{index[0]+1}/{len(rows)} | {row[KEY]}\n'
                        f'A: {row["label_a_task"]}/{row["label_a_commune"]} | '
                        f'B: {row["label_b_task"]}/{row["label_b_commune"]}\n'
                        f'Ghi chú A: {current.get("notes", "")}\n'
                        f'Ghi chú B: {by_b[row[KEY]].get("notes", "")}\n\n')
            for unit in document[max(0, position-3):position+4]:
                marker = '>>> UNIT ĐANG ĐỐI SOÁT' if unit[KEY] == row[KEY] else 'Ngữ cảnh'
                text.insert('end', f'{marker} | {unit["source_locations"]}\n{unit["unit_text"]}\n\n')
            text.configure(state='disabled')
            reason.delete('1.0', 'end')
            reason.insert('end', row['rationale'])
        def save(task, commune):
            try:
                row = rows[index[0]]
                resolve(row, task, commune, args.adjudicator_id, reason.get('1.0', 'end').strip())
                storage.write_csv_atomic(output, COLUMNS, rows)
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
            index[0] = max(0, min(len(rows)-1, index[0]+delta))
            show()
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
