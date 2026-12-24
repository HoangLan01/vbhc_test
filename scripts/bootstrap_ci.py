"""Khoảng tin cậy bootstrap theo cụm cho các kết quả đã chấm (holdout, E5, OOF group-CV).

Nguyên tắc:
- Chỉ đọc dự đoán và nhãn gold đã có. Không chạy mô hình, không đổi ngưỡng, không đổi nhãn.
- Trước khi lấy mẫu, số đếm tái tạo phải khớp tuyệt đối với metrics.json gốc; lệch thì dừng.
- Lấy mẫu lại theo cụm (nhóm gần trùng hoặc tài liệu), vì các đơn vị trong một tài liệu không độc lập.
- So sánh hai hệ thống là bootstrap ghép cặp: cùng một mẫu cụm cho cả hai hệ thống.
- Khoảng tin cậy phần trăm (percentile) 95%, B và seed cố định, ghi vào manifest.
- Thư mục kết quả mới; không ghi đè lượt đã có.

Chạy:  .\\.venv\\Scripts\\python.exe scripts\\bootstrap_ci.py
"""
import argparse
import csv
import hashlib
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HOLDOUT_DIR = 'data/annotations/research_refresh/20261207_074912_493f94d5/holdout_labels_v1'
INPUTS = dict(
    holdout_v1='results/refresh_holdout/20261215_020705_950f57a3',
    holdout_v2='results/refresh_holdout_v2/20261222_160042_5c04d52d',
    holdout_split=f'{HOLDOUT_DIR}/holdout_split.csv',
    e5_v1='results/e5_pipeline/20261217_frozen_v1/automatic_evaluation_v1',
    e5_v2='results/e5_pipeline/20261223_groupcv_v2/automatic_evaluation_v1',
    oof='results/unit_detection_cv/20261222_143431_groupcv_285022/oof_predictions.jsonl',
)
OOF_CONFIG, OOF_EPOCH = 'w4', 5            # cấu hình đã chốt (final_w4_e5)
OOF_THRESHOLDS = dict(task=0.5, commune_conditional=0.35)   # ngưỡng sau điều chỉnh, đã công bố
COUNT_KEYS = ('tp', 'fp', 'fn', 'tn')


# ---------------------------------------------------------------- chỉ số (vector hóa)
def _div(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    return np.divide(a, b, out=np.zeros(np.broadcast(a, b).shape), where=b != 0)


def metrics(c):
    """c: mảng (..., 4) theo thứ tự tp, fp, fn, tn. Mẫu số 0 cho giá trị 0."""
    c = np.asarray(c, dtype=float)
    tp, fp, fn, tn = c[..., 0], c[..., 1], c[..., 2], c[..., 3]
    p, r = _div(tp, tp + fp), _div(tp, tp + fn)
    f1 = _div(2 * tp, 2 * tp + fp + fn)
    spec = _div(tn, tn + fp)
    f1_neg = _div(2 * tn, 2 * tn + fp + fn)
    return dict(precision=p, recall=r, f1=f1, specificity=spec,
                macro_f1=(f1 + f1_neg) / 2, balanced_accuracy=(r + spec) / 2)


def binary_counts(gold, pred):
    gold, pred = int(gold), int(pred)
    return (gold & pred, (1 - gold) & pred, gold & (1 - pred), (1 - gold) & (1 - pred))


# ---------------------------------------------------------------- bootstrap
def cluster_weights(n_clusters, n_boot, seed):
    """Ma trận (B, G): số lần mỗi cụm được chọn trong từng mẫu bootstrap."""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_clusters, size=(n_boot, n_clusters))
    w = np.zeros((n_boot, n_clusters), dtype=np.int64)
    np.add.at(w, (np.repeat(np.arange(n_boot), n_clusters), idx.ravel()), 1)
    return w


def summarize(point, samples, level=0.95):
    lo, hi = np.percentile(samples, [(1 - level) / 2 * 100, (1 + level) / 2 * 100])
    return dict(point=float(point), ci_low=float(lo), ci_high=float(hi), boot_se=float(np.std(samples, ddof=1)))


def bootstrap_block(per_cluster, weights, metric_names):
    """per_cluster: dict system -> mảng (G, 4). Trả CI từng hệ thống và hiệu (hệ thống sau - hệ thống đầu)."""
    systems = list(per_cluster)
    out, boot = {}, {}
    for s in systems:
        arr = np.asarray(per_cluster[s], dtype=float)
        point = metrics(arr.sum(0))
        samp = metrics(weights @ arr)
        boot[s] = samp
        out[s] = dict(counts=dict(zip(COUNT_KEYS, map(int, arr.sum(0)))),
                      **{m: summarize(point[m], samp[m]) for m in metric_names})
    if len(systems) == 2:
        a, b = systems
        pa, pb = (metrics(np.asarray(per_cluster[s], float).sum(0)) for s in systems)
        diff = {}
        for m in metric_names:
            d = boot[b][m] - boot[a][m]
            diff[m] = dict(summarize(pb[m] - pa[m], d),
                           share_boot_diff_gt_0=float(np.mean(d > 0)),
                           share_boot_diff_lt_0=float(np.mean(d < 0)),
                           ci_excludes_0=bool(np.percentile(d, 2.5) > 0 or np.percentile(d, 97.5) < 0))
        out[f'diff_{b}_minus_{a}'] = diff
    return out


# ---------------------------------------------------------------- đọc dữ liệu
def read_jsonl(path):
    with open(path, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def read_csv(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def check_counts(name, got, expected):
    exp = tuple(int(expected.get(k, 0)) for k in COUNT_KEYS)
    if tuple(int(x) for x in got) != exp:
        raise ValueError(f'{name}: số đếm tái tạo {tuple(got)} khác metrics.json {exp}; dừng.')


def holdout_clusters(root):
    """Đếm theo nhóm gần trùng cho hai lượt holdout, ghép theo annotation_unit_id."""
    doc_group = {r['document_id']: r['split_group_id'] for r in read_csv(root / INPUTS['holdout_split'])}
    runs = {}
    for key in ('holdout_v1', 'holdout_v2'):
        rows = read_jsonl(root / INPUTS[key] / 'predictions.jsonl')
        runs[key] = {r['annotation_unit_id']: r for r in rows}
    if set(runs['holdout_v1']) != set(runs['holdout_v2']):
        raise ValueError('Hai lượt holdout không cùng tập đơn vị.')
    groups = sorted(set(doc_group.values()))
    gi = {g: i for i, g in enumerate(groups)}
    blocks = {t: {k: np.zeros((len(groups), 4)) for k in runs} for t in ('E1', 'E2_oracle', 'joint_relevant_unit')}
    for uid, r1 in runs['holdout_v1'].items():
        for key in runs:
            r = runs[key][uid]
            if (r['document_id'], int(r['gold_task_present']), int(r['gold_commune_relevance'])) != (
                    r1['document_id'], int(r1['gold_task_present']), int(r1['gold_commune_relevance'])):
                raise ValueError(f'Gold/tài liệu khác nhau giữa hai lượt tại {uid}.')
            g = gi[doc_group[r['document_id']]]
            gt, gc = int(r['gold_task_present']), int(r['gold_commune_relevance'])
            blocks['E1'][key][g] += binary_counts(gt, r['pred_task_present'])
            if gt == 1:
                blocks['E2_oracle'][key][g] += binary_counts(gc, r['pred_commune_oracle'])
            blocks['joint_relevant_unit'][key][g] += binary_counts(gt * gc, r['pred_commune_relevance'])
    for key in runs:
        m = json.load(open(root / INPUTS[key] / 'metrics.json', encoding='utf-8'))['metrics']
        for t in blocks:
            check_counts(f'{key}/{t}', blocks[t][key].sum(0), m[t])
    return blocks, len(groups)


def e5_clusters(root):
    """Đếm theo tài liệu cho E5: phát hiện nhiệm vụ và bản ghi đúng hoàn toàn (kèm đơn vị)."""
    per = {}
    for key in ('e5_v1', 'e5_v2'):
        d = defaultdict(lambda: dict(matched=0, fp=0, fn=0, strict=0))
        for r in read_csv(root / INPUTS[key] / 'automatic_matching.csv'):
            x = d[r['document_id']]
            if r['kind'] == 'matched_by_automatic_protocol':
                x['matched'] += 1
                x['strict'] += r['strict_record_correct'] == 'True'
            elif r['kind'] == 'unmatched_prediction_FP':
                x['fp'] += 1
            elif r['kind'] == 'unmatched_gold_FN':
                x['fn'] += 1
            else:
                raise ValueError(f'kind lạ: {r["kind"]}')
        per[key] = d
    docs = sorted(set(per['e5_v1']) | set(per['e5_v2']))
    blocks = {t: {k: np.zeros((len(docs), 4)) for k in per} for t in ('task_detection', 'strict_complete_record_with_unit')}
    for i, doc in enumerate(docs):
        gold_n = {k: per[k][doc]['matched'] + per[k][doc]['fn'] for k in per}
        if gold_n['e5_v1'] != gold_n['e5_v2']:
            raise ValueError(f'Số gold khác nhau giữa hai lượt E5 ở tài liệu {doc}.')
        for k in per:
            x = per[k][doc]
            n_pred = x['matched'] + x['fp']
            blocks['task_detection'][k][i] = (x['matched'], x['fp'], x['fn'], 0)
            blocks['strict_complete_record_with_unit'][k][i] = (x['strict'], n_pred - x['strict'], gold_n[k] - x['strict'], 0)
    n_docs = {}
    for k in per:
        m = json.load(open(root / INPUTS[k] / 'metrics.json', encoding='utf-8'))
        n_docs[k] = m['n_documents']
        for t in blocks:
            check_counts(f'{k}/{t}', blocks[t][k].sum(0), m[t])
    return blocks, len(docs), n_docs


def oof_clusters(root):
    rows = [r for r in read_jsonl(root / INPUTS['oof']) if r['config'] == OOF_CONFIG and int(r['epoch']) == OOF_EPOCH]
    if len({r['annotation_unit_id'] for r in rows}) != len(rows):
        raise ValueError('OOF có đơn vị trùng.')
    groups = sorted({str(r['group']) for r in rows})
    gi = {g: i for i, g in enumerate(groups)}
    blocks = {t: {'oof_w4_e5': np.zeros((len(groups), 4))} for t in ('E1', 'E2_oracle', 'joint_relevant_unit')}
    tt, tc = OOF_THRESHOLDS['task'], OOF_THRESHOLDS['commune_conditional']
    for r in rows:
        g = gi[str(r['group'])]
        gt, gc = int(r['gold_task']), int(r['gold_commune'])
        pt, pc = int(r['p_task'] >= tt), int(r['p_commune'] >= tc)
        blocks['E1']['oof_w4_e5'][g] += binary_counts(gt, pt)
        if gt == 1:
            blocks['E2_oracle']['oof_w4_e5'][g] += binary_counts(gc, pc)
        blocks['joint_relevant_unit']['oof_w4_e5'][g] += binary_counts(gt * gc, pt * pc)
    plan = json.load(open(root / INPUTS['holdout_v2'] / 'evaluation_plan.json', encoding='utf-8'))
    ref = plan['threshold_amendment']['oof_metrics_at_amended_thresholds']
    for t in blocks:
        check_counts(f'oof/{t}', blocks[t]['oof_w4_e5'].sum(0), ref[t])
    return blocks, len(groups), len(rows)


# ---------------------------------------------------------------- chạy
HOLDOUT_METRICS = dict(E1=('precision', 'recall', 'f1', 'specificity'),
                       E2_oracle=('precision', 'recall', 'f1', 'specificity', 'macro_f1', 'balanced_accuracy'),
                       joint_relevant_unit=('precision', 'recall', 'f1'))
E5_METRICS = ('precision', 'recall', 'f1')


def run(root=ROOT, n_boot=10000, seed=20261223, out_dir=None):
    root = Path(root)
    hb, n_hg = holdout_clusters(root)
    eb, n_ed, n_docs_meta = e5_clusters(root)
    ob, n_og, n_ou = oof_clusters(root)
    wh = cluster_weights(n_hg, n_boot, seed)
    we = cluster_weights(n_ed, n_boot, seed + 1)
    wo = cluster_weights(n_og, n_boot, seed + 2)
    result = dict(
        holdout=dict(cluster='split_group_id (nhóm gần trùng)', n_clusters=n_hg, n_units=1342,
                     systems=dict(holdout_v1='M2, ngưỡng 0,5/0,5 (lượt chấm 1)',
                                  holdout_v2='M3, ngưỡng 0,5/0,35 (lượt chấm 2)'),
                     tasks={t: bootstrap_block(hb[t], wh, HOLDOUT_METRICS[t]) for t in hb}),
        e5=dict(cluster='document_id (tài liệu PDF)', n_clusters=n_ed, n_documents_metrics=n_docs_meta,
                note='Tài liệu không có gold và không có dự đoán ở cả hai lượt không xuất hiện trong bảng khớp; '
                     'chúng không đóng góp số đếm nên không ảnh hưởng chỉ số.',
                systems=dict(e5_v1='Lượt 1, bộ nhận diện M1', e5_v2='Lượt 2, bộ nhận diện M3'),
                tasks={t: bootstrap_block(eb[t], we, E5_METRICS) for t in eb}),
        oof=dict(cluster='group (nhóm gần trùng)', n_clusters=n_og, n_units=n_ou,
                 config=OOF_CONFIG, epoch=OOF_EPOCH, thresholds=OOF_THRESHOLDS,
                 caveat='OOF đã dùng để chọn cấu hình/epoch nên ước lượng điểm lạc quan; CI chỉ mô tả biến động lấy mẫu, '
                        'không hiệu chỉnh độ lạc quan do chọn mô hình.',
                 tasks={t: bootstrap_block(ob[t], wo, HOLDOUT_METRICS[t]) for t in ob}),
    )
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    out = Path(out_dir) if out_dir else root / 'results' / 'bootstrap_ci' / f'{stamp}_cluster_B{n_boot}'
    if out.exists():
        raise ValueError(f'{out} đã tồn tại; không ghi đè.')
    out.mkdir(parents=True)
    manifest = dict(
        created_utc=datetime.now(timezone.utc).isoformat(), n_boot=n_boot, seed=seed,
        seed_note='holdout dùng seed, E5 dùng seed+1, OOF dùng seed+2',
        method='cluster (block) bootstrap, percentile 95%; ghép cặp giữa hai hệ thống trên cùng mẫu cụm; '
               'chỉ số tính từ tổng số đếm (micro) của mẫu; mẫu số 0 cho giá trị 0',
        scope='PHAN_TICH_BO_SUNG_SAU_KHI_CHAM; không chạy mô hình, không đổi ngưỡng, không dùng để chọn mô hình',
        counts_verified_against_metrics_json=True,
        no_multiple_comparison_adjustment=True,
        script_sha256=sha256(Path(__file__)),
        input_sha256={rel: sha256(root / rel) for rel in [
            INPUTS['holdout_split'], f"{INPUTS['holdout_v1']}/predictions.jsonl", f"{INPUTS['holdout_v1']}/metrics.json",
            f"{INPUTS['holdout_v2']}/predictions.jsonl", f"{INPUTS['holdout_v2']}/metrics.json",
            f"{INPUTS['holdout_v2']}/evaluation_plan.json",
            f"{INPUTS['e5_v1']}/automatic_matching.csv", f"{INPUTS['e5_v1']}/metrics.json",
            f"{INPUTS['e5_v2']}/automatic_matching.csv", f"{INPUTS['e5_v2']}/metrics.json", INPUTS['oof']]},
    )
    (out / 'bootstrap_ci.json').write_text(json.dumps(dict(manifest=manifest, results=result), ensure_ascii=False, indent=2), encoding='utf-8')
    write_paper_csv(out / 'ci_for_paper.csv', result)
    return out, result


def write_paper_csv(path, result):
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['block', 'task', 'system', 'metric', 'point_pct', 'ci_low_pct', 'ci_high_pct', 'ci_excludes_0'])
        for block, b in result.items():
            for task, t in b['tasks'].items():
                for system, s in t.items():
                    for metric, v in s.items():
                        if metric == 'counts':
                            continue
                        w.writerow([block, task, system, metric, f"{v['point']*100:.2f}", f"{v['ci_low']*100:.2f}",
                                    f"{v['ci_high']*100:.2f}", v.get('ci_excludes_0', '')])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--n-boot', type=int, default=10000)
    ap.add_argument('--seed', type=int, default=20261223)
    a = ap.parse_args(argv)
    out, result = run(n_boot=a.n_boot, seed=a.seed)
    print(f'OK {out.relative_to(ROOT)}')
    for block, b in result.items():
        for task, t in b['tasks'].items():
            for system, s in t.items():
                f1 = s.get('macro_f1' if task == 'E2_oracle' else 'f1')
                name = 'macro_f1' if task == 'E2_oracle' else 'f1'
                print(f"{block:8s} {task:34s} {system:32s} {name:8s} {f1['point']*100:6.2f} "
                      f"[{f1['ci_low']*100:6.2f}; {f1['ci_high']*100:6.2f}]")


if __name__ == '__main__':
    sys.exit(main())
