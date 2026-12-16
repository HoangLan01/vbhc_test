"""Báo cáo review HTML cục bộ: xem nguồn, chọn span, xuất sửa đổi; không gọi mạng."""
import hashlib
import html
import json


def render(path, rows, negative, summary):
    payload = json.dumps(rows, ensure_ascii=False).replace('<', '\\u003c').replace('&', '\\u0026')
    candidate_hash = hashlib.sha256((path.parent/'candidates.json').read_bytes()).hexdigest()
    labels = dict(source_text='Quote nhiệm vụ', task_text='Nội dung nhiệm vụ', source_actor='Chủ thể trong nguồn',
                  actor_role='Vai trò', deadline_raw='Hạn nguyên văn', deadline_iso='Ngày ISO',
                  deadline_type='Loại hạn', deliverable='Sản phẩm')
    cards = []
    for i, row in enumerate(rows):
        key = row['task_id']
        fields = ''.join(f'<label>{html.escape(title)}<textarea readonly data-field="{field}" rows="2">'
            f'{html.escape(row["fields"].get(field,""))}</textarea></label>' for field, title in labels.items())
        flags = ' · '.join(row['flags'])
        alternatives = row.get('alternatives', {}).get('source_actor', '')
        cards.append(f'<article id="card-{i}" data-index="{i}" data-split="{row["split"]}" data-disagree="{int(bool(alternatives and alternatives!=row["fields"]["source_actor"]))}">'
            f'<h2>{i+1}. {html.escape(row["document_id"])} <span>{row["split"].upper()}</span></h2>'
            f'<small>{html.escape(key)} · {html.escape(row["annotation_unit_id"])}</small>'
            f'<p class="flags">{html.escape(flags)}</p>'
            '<details><summary>Mở context nguồn để chọn trường / đối chiếu task</summary>'
            f'<pre class="source" data-index="{i}">{html.escape(row["context_text"])}</pre></details>'
            f'<p class="neural">Phương án chủ thể từ PhoBERT (chưa duyệt): {html.escape(alternatives) or "trống"}</p>'
            f'<div class="fields">{fields}</div><div class="tools">'
            '<select class="destination">'+''.join(f'<option value="{field}">{html.escape(title)}</option>' for field, title in labels.items() if field not in {'deadline_iso','deadline_type'})+'</select>'
            '<button type="button" class="fill">Chọn chữ nguồn → Điền</button>'
            '<button type="button" class="clear">Xóa trường đang chọn</button>'
            '<label>Task <select class="action"><option value="keep">Giữ để duyệt</option><option value="exclude">Loại khỏi lô huấn luyện</option></select></label>'
            '<span class="edit-status">Chưa có thao tác sửa</span></div></article>')
    template = r'''<!doctype html><html lang="vi"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'none'">
<title>Gói nhãn trường TRAIN/DEV — chờ người xác nhận</title>
<style>body{font:15px/1.6 system-ui;background:#f2f5fa;color:#182537;max-width:1350px;margin:25px auto;padding:0 22px}header,article{background:white;padding:22px;border:1px solid #d6deeb;border-radius:10px;margin:16px 0}h1{font-size:25px}h2{font-size:17px}h2 span{float:right;background:#e7f3eb;padding:2px 12px;border-radius:6px}.fields{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}textarea{display:block;width:100%;box-sizing:border-box;font:14px/1.5 system-ui;background:#f9fbfe;border:1px solid #cbd5e3;border-radius:5px;padding:8px}pre{white-space:pre-wrap;max-height:480px;overflow:auto;background:#f8fafc;border-left:4px solid #487aac;padding:14px;tab-size:4}.tools,.filter{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:14px}button,select,input{font:inherit;padding:7px;border:1px solid #b8c6d8;border-radius:5px}button{cursor:pointer;background:#e7f0fc}.flags{font-size:12px;color:#79511f;overflow-wrap:anywhere}.neural{background:#fff6df;padding:8px}small{overflow-wrap:anywhere}.sticky{position:sticky;top:0;background:#eaf0f8;padding:10px;z-index:1}.hide{display:none}.note{color:#85521b}.edit-status{font-size:12px}#message{color:#963b22}footer{padding:25px}a{color:#185fa3}@media(max-width:800px){.fields{grid-template-columns:1fr}}</style>
<header><h1>Gói nhãn trường TRAIN/DEV — chờ bạn xác nhận</h1>
<p>__COUNTS__. Giữ ID và split cũ; giữ riêng __NEGATIVE__ unit âm đã approved (chỉ tái dùng nhãn không có task) và __CONFLICTS__ đề xuất mâu thuẫn, không đưa chúng vào lô task.</p>
<p class="note"><b>Đây là gói máy điền sẵn, chưa là gold và chưa được phép fine-tune target.</b> Trường trống hiện là chưa có đề xuất. Khi duyệt, cần kiểm tra cả trường vắng mặt, đúng task và đúng liên kết chủ thể/hạn/sản phẩm.</p>
<p>Nguồn hiện trong từng thẻ. Mở context, bôi chữ trong một nguồn, chọn tên trường rồi bấm Điền. Nội dung/quote và các trường nguyên văn không được sửa tự do để tránh mất span. Vai trò chỉ chọn cụm “chủ trì/phối hợp/thông tin/không rõ” có căn cứ. Ngày ISO chỉ sinh khi hạn có ngày đầy đủ. Sửa phức tạp/tách-gộp task: dùng workbench nguồn và tạo lại gói từ revision mới.</p>
<p><a href="candidates.json">Bản đề xuất + span</a> · <a href="summary.json">Thống kê</a> · <a href="excluded_conflicts.csv">Đề xuất mâu thuẫn giữ riêng</a> · <a href="packet_manifest.json">Manifest/fingerprint</a></p>
</header><div class="sticky"><div class="filter"><select id="split"><option value="all">TRAIN và DEV</option><option value="train">TRAIN</option><option value="dev">DEV</option></select><label><input id="disagree" type="checkbox">Chỉ mục chủ thể bất đồng PhoBERT/luật</label><input id="search" placeholder="Tìm ID / chữ trong task"><span id="visible"></span></div></div>
<div id="cards">__CARDS__</div><footer><h2>Lưu bản sửa để nghiệm thu</h2><p>File xuất chỉ chứa quyết định/sửa của bạn; không tự sửa gói nguồn hoặc tự bắt đầu train. Nếu đồng ý nguyên gói, có thể xác nhận gói theo fingerprint trong hội thoại, không cần bấm từng thẻ.</p>
<label><input type="checkbox" id="attest">Tôi đã rà các task, liên kết trường và trường trống của toàn bộ gói; các mục giữ lại được chấp nhận cho TRAIN/DEV.</label><p><button type="button" id="download">Tải file sửa/giữ/loại</button> <span id="message"></span></p></footer>
<script id="data" type="application/json">__DATA__</script><script>
const rows=JSON.parse(document.getElementById('data').textContent), candidateHash='__HASH__';
function refresh(){let n=0;const split=document.getElementById('split').value,disagree=document.getElementById('disagree').checked,q=document.getElementById('search').value.toLocaleLowerCase();document.querySelectorAll('article').forEach(card=>{let show=(split==='all'||card.dataset.split===split)&&(!disagree||card.dataset.disagree==='1')&&(!q||card.textContent.toLocaleLowerCase().includes(q));card.classList.toggle('hide',!show);if(show)n++});document.getElementById('visible').textContent=n+' task';}
['split','disagree','search'].forEach(id=>document.getElementById(id).addEventListener('input',refresh));
function project(row,a,b){let offset=0,refs=[];for(const ref of row.context_refs){const length=ref.end-ref.start,left=Math.max(a,offset),right=Math.min(b,offset+length);if(left<right)refs.push({...ref,start:ref.start+left-offset,end:ref.start+right-offset});offset+=length+1;}return refs;}
function setField(card,field,value,refs){const row=rows[Number(card.dataset.index)];row.fields[field]=value;if(field==='actor_role'){row.role_evidence=refs;}else{row.evidence[field]=refs;}card.querySelector('[data-field="'+field+'"]').value=value;card.querySelector('.edit-status').textContent='Đã sửa trong bộ nhớ, chưa xuất/chưa duyệt';if(field==='deadline_raw'){const types=value.toLowerCase();row.fields.deadline_type=!value?'':/hàng\s+(tháng|quý|năm|tuần)/u.test(types)?'định kỳ':types.startsWith('trước')?'trước ngày':types.startsWith('chậm nhất')?'chậm nhất':/không quá|trong thời hạn|kể từ/u.test(types)?'tương đối':/quý|tháng/u.test(types)?'trong khoảng':'không rõ';const matches=[...value.matchAll(/(?<!\d)(\d{1,2})\s*[\/.-]\s*(\d{1,2})\s*[\/.-]\s*(\d{4})(?!\d)|ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})/giu)];row.fields.deadline_iso='';if(matches.length===1){const m=matches[0],day=m[1]||m[4],month=m[2]||m[5],year=m[3]||m[6];row.fields.deadline_iso=year+'-'+month.padStart(2,'0')+'-'+day.padStart(2,'0');}card.querySelector('[data-field="deadline_type"]').value=row.fields.deadline_type;card.querySelector('[data-field="deadline_iso"]').value=row.fields.deadline_iso;}}
document.querySelectorAll('article').forEach(card=>{card.querySelector('.action').addEventListener('change',ev=>{rows[Number(card.dataset.index)].action=ev.target.value;});card.querySelector('.fill').addEventListener('mousedown',ev=>ev.preventDefault());card.querySelector('.fill').addEventListener('click',()=>{const selection=window.getSelection(),pre=card.querySelector('.source');if(!selection.rangeCount||selection.isCollapsed){alert('Bôi chữ trong context nguồn của task này.');return;}const range=selection.getRangeAt(0);if(!pre.contains(range.startContainer)||!pre.contains(range.endContainer)){alert('Chỉ chọn chữ trong một context nguồn.');return;}const before=range.cloneRange();before.selectNodeContents(pre);before.setEnd(range.startContainer,range.startOffset);let a=Array.from(before.toString()).length,b=a+Array.from(range.toString()).length,row=rows[Number(card.dataset.index)],chars=Array.from(row.context_text);while(a<b&&/\s/u.test(chars[a]))a++;while(b>a&&/\s/u.test(chars[b-1]))b--;const field=card.querySelector('.destination').value;let value=chars.slice(a,b).join('');if(field==='actor_role')value=value.toLocaleLowerCase();setField(card,field,value,project(row,a,b));});card.querySelector('.clear').addEventListener('click',()=>setField(card,card.querySelector('.destination').value,'',[]));});
document.getElementById('download').addEventListener('click',()=>{if(!document.getElementById('attest').checked){document.getElementById('message').textContent='Cần xác nhận đã rà toàn bộ gói trước khi xuất quyết định.';return;}const output={candidate_sha256:candidateHash,edits:rows.map(row=>({task_id:row.task_id,fields:row.fields,evidence:row.evidence,role_evidence:row.role_evidence,action:row.action,human_normalized_task_text:row.human_normalized_task_text}))};const blob=new Blob([JSON.stringify(output,null,2)],{type:'application/json'}),a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='target_field_review_decisions.json';a.click();URL.revokeObjectURL(a.href);document.getElementById('message').textContent='Đã xuất file sửa; gói nguồn vẫn pending cho tới nghiệm thu riêng.';});refresh();
</script></html>'''
    text = template.replace('__COUNTS__', html.escape(f"{summary['tasks']} đề xuất task: tái dùng {summary['positive_units']} unit dương đã gán, bổ sung {summary.get('additional_dev_proposals', 0)} nguồn DEV chưa gán; phân bố {summary['tasks_by_split']}"))
    text = text.replace('__NEGATIVE__', str(len(negative))).replace('__CONFLICTS__', str(summary['excluded_conflicts']))
    text = text.replace('__CARDS__', ''.join(cards)).replace('__DATA__', payload).replace('__HASH__', candidate_hash)
    path.write_text(text, encoding='utf-8')
