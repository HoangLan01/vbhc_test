"""Ba đối chứng phân phòng theo từng task: luật, embedding, hybrid có ràng buộc."""
import math
from datetime import date

import task_workbench_core as rules


def cosine(a, b):
    if len(a) != len(b) or not a or not all(math.isfinite(x) for x in list(a)+list(b)):
        raise ValueError('Vector embedding không hợp lệ.')
    norm = math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
    return sum(x*y for x, y in zip(a, b))/norm if norm else 0.


def unit_description(unit):
    """Chỉ mô tả chức năng trong danh mục, không dùng các quyết định gold."""
    groups = [g['title'] + ': ' + ', '.join(g['keywords']) for g in unit.get('function_groups', [])]
    return unit['unit_name'] + '. ' + '. '.join(groups or [', '.join(unit['keywords'])])


class Router:
    def __init__(self, config, config_hash, encoder=None, threshold=.35, margin=.05, alpha=.75):
        if not 0 <= alpha <= 1 or not -1 <= threshold <= 1 or margin < 0:
            raise ValueError('Tham số routing không hợp lệ.')
        self.config, self.config_hash, self.encoder = config, config_hash, encoder
        self.threshold, self.margin, self.alpha = threshold, margin, alpha
        self.unit_vectors = None

    def predict(self, task_text, as_of, method):
        if method not in {'rule', 'embedding', 'hybrid'}:
            raise ValueError('Phương pháp routing không được khai báo.')
        date.fromisoformat(as_of)
        if not self.config.get('confirmed') or not self.config.get('catalog_complete'):
            raise ValueError('Cần danh mục phòng đã xác nhận.')
        lexical = rules.route({'fields': {'task_text': task_text}}, self.config, self.config_hash, as_of)
        if method == 'rule':
            return dict(pred_unit=lexical['proposed_unit'], candidates=[r['unit_id'] for r in lexical['candidates']],
                abstain=lexical['abstain'], reason=lexical['reason'], details=lexical)
        if self.encoder is None:
            raise ValueError('Thiếu encoder cục bộ; không tự thay embedding bằng luật.')
        units = self.config['units']
        if self.unit_vectors is None:
            vectors = self.encoder.encode([unit_description(u) for u in units])
            if len(vectors) != len(units):
                raise ValueError('Số vector phòng không khớp.')
            self.unit_vectors = dict(zip([u['unit_id'] for u in units], vectors))
        vectors = self.encoder.encode([task_text])
        if len(vectors) != 1:
            raise ValueError('Số vector task không khớp.')
        blocked = {r['unit_id'] for r in lexical['excluded_candidates']} if method == 'hybrid' else set()
        hits = {r['unit_id']: r['score'] for r in lexical['candidates']}
        max_hits = max(hits.values(), default=1)
        ranked = []
        for unit in units:
            if (not unit.get('valid_from') or as_of < unit['valid_from']
                    or unit.get('valid_to') and as_of > unit['valid_to'] or unit['unit_id'] in blocked):
                continue
            semantic = cosine(vectors[0], self.unit_vectors[unit['unit_id']])
            keyword = hits.get(unit['unit_id'], 0)/max_hits
            score = semantic if method == 'embedding' else self.alpha*semantic+(1-self.alpha)*keyword
            ranked.append(dict(unit_id=unit['unit_id'], score=score, semantic_score=semantic,
                keyword_score=keyword, authority_source=unit['authority_source'],
                source_sha256=unit['source_sha256']))
        ranked.sort(key=lambda r: (-r['score'], r['unit_id']))
        gap = ranked[0]['score']-ranked[1]['score'] if len(ranked) > 1 else 1.
        guard = method == 'hybrid' and bool(lexical['review_triggers'] or lexical['excluded_candidates'])
        abstain = not ranked or guard or ranked[0]['score'] < self.threshold or gap < self.margin
        return dict(pred_unit='' if abstain else ranked[0]['unit_id'], candidates=[r['unit_id'] for r in ranked],
            abstain=bool(abstain), reason='documented_scope_or_shared_function_review' if guard else
            'no_effective_candidates' if not ranked else 'low_similarity_or_margin' if abstain else 'ranked',
            details=dict(scores=ranked, review_triggers=lexical['review_triggers'],
                         excluded_candidates=lexical['excluded_candidates'], score_type='similarity_not_probability'))
