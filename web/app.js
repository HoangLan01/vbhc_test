'use strict';
const $ = (q) => document.querySelector(q);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const roles = {admin:'Quản trị',clerk:'Văn thư',manager:'Trưởng phòng',staff:'Chuyên viên'};
const labels = {suggested:'Cần duyệt',draft_edited:'Đang chỉnh sửa',reviewed:'Đã duyệt trường',assigned:'Đã giao',in_progress:'Đang xử lý',submitted:'Chờ nghiệm thu',completed:'Hoàn thành',returned:'Yêu cầu bổ sung'};
let user, csrf, needsSetup = false, sessions = [], view = null, selected = '', units = [], people = [], selectedSegments = new Set();
const central = () => ['admin','clerk'].includes(user?.role);
const badge = (text, type='') => `<span class="badge ${type}">${esc(text)}</span>`;
async function api(path, options={}) {
  const response = await fetch('/api'+path, {credentials:'same-origin',...options,headers:{'Content-Type':'application/json','X-CSRF-Token':csrf || '',...options.headers}});
  let data;
  try { data = await response.json(); } catch { throw new Error('Máy chủ chưa trả được kết quả. Thử lại sau.'); }
  if (!response.ok) {
    if (response.status === 401 && user) { user=null; $('#shell').hidden=true; $('#auth').hidden=false; }
    const message = typeof data.detail === 'string' ? data.detail : 'Thông tin chưa hợp lệ. Kiểm tra các trường bắt buộc.';
    throw new Error(message);
  }
  return data;
}
const post = (path,data) => api(path,{method:'POST',body:JSON.stringify(data)});
function toast(text,error=false) { const node=$('#toast'); node.textContent=text; node.className=error?'error-toast':''; node.hidden=false; clearTimeout(toast.timer); toast.timer=setTimeout(()=>node.hidden=true,6000); }
async function busy(button, work) { if(button)button.disabled=true; try { return await work(); } catch(e) {toast(e.message,true);} finally {if(button)button.disabled=false;} }
function permissions() { document.querySelectorAll('.central-only').forEach(e=>e.hidden=!central()); document.querySelectorAll('.admin-only').forEach(e=>e.hidden=user.role!=='admin'); }
function page(name) { for(const p of ['documents','detail','users']) $('#'+p+'-page').hidden=p!==name; document.querySelectorAll('.nav').forEach(e=>e.classList.toggle('active',e.dataset.page===name || (name==='detail'&&e.dataset.page==='documents'))); $('#breadcrumb').textContent=name==='users'?'Tài khoản & phân quyền':name==='detail'?'Văn bản / Chi tiết xử lý':'Văn bản & nhiệm vụ'; }
async function enter(data) { user=data.user;csrf=data.csrf;$('#auth').hidden=true;$('#shell').hidden=false;$('#identity').textContent=user.display_name+' · '+user.username;$('#role-badge').textContent=roles[user.role];permissions(); [units,people]=await Promise.all([api('/units'),api('/users')]);page('documents');await reload(); }
async function reload() { sessions=await api('/sessions');renderSessions(); }
function renderSessions() {
  const good=sessions.filter(s=>!s.error), query=$('#search').value.toLocaleLowerCase('vi');
  $('#stats').innerHTML=[['Hồ sơ được phép xem',good.length],['Nhiệm vụ',good.reduce((n,s)=>n+s.task_count,0)],['Đã duyệt trường',good.reduce((n,s)=>n+s.reviewed,0)]].map(([label,n])=>`<div class="stat"><span>${label}</span><strong>${n}</strong></div>`).join('');
  const filtered=sessions.filter(s=>(s.title||s.session_id).toLocaleLowerCase('vi').includes(query));
  $('#sessions').innerHTML=filtered.map(s=>s.error?`<tr><td><strong>${esc(s.session_id)}</strong><small class="error">${esc(s.error)}</small></td><td colspan="4">${badge('Cần kiểm tra','warn')}</td></tr>`:`<tr><td><strong>${esc(s.title)}</strong><small>${esc(s.session_id)}</small></td><td>${s.task_count}</td><td>${s.reviewed} / ${s.task_count}</td><td>${badge(s.preview_only?'Xem thử':'Cấu hình xác nhận',s.preview_only?'warn':'ok')}</td><td><button class="subtle open-session" data-sid="${esc(s.session_id)}">Mở hồ sơ</button></td></tr>`).join('');
  $('#empty').hidden=filtered.length>0;
}
async function openSession(sid) { view=await api('/sessions/'+encodeURIComponent(sid));selected=view.tasks[0]?.task_id||'';selectedSegments.clear();page('detail');renderDetail(); }
function renderDetail() {
  $('#doc-title').textContent=view.title;$('#doc-meta').textContent=view.document_id+' · Phiên bản '+view.revision+' · '+view.segments.length+' đoạn nguồn';
  $('#preview-notice').hidden=!view.preview_only;
  const base='/api/sessions/'+encodeURIComponent(view.session_id);
  $('#source-link').href=base+'/source';$('#export').href=base+'/export';
  $('#source-frame').removeAttribute('src');$('#source-frame').hidden=true;$('#source-segments').hidden=false;$('#show-text').classList.add('active');$('#show-pdf').classList.remove('active');
  renderSources();renderTasks();permissions();$('#audit').textContent='Mỗi thay đổi nhiệm vụ được lưu cùng người duyệt, thời gian và bản sao trước đó.';
}
function renderSources() {
  const task=view.tasks.find(t=>t.task_id===selected), linked=new Set(task?.member_segment_ids||[]);
  $('#source-segments').innerHTML=view.segments.map(s=>`<article class="segment ${linked.has(s.segment_id)||selectedSegments.has(s.segment_id)?'selected':''}" data-segment="${esc(s.segment_id)}" tabindex="0"><small>${central()?`<input type="checkbox" class="segment-check" aria-label="Chọn đoạn ${esc(s.segment_id)}" ${selectedSegments.has(s.segment_id)?'checked':''}> `:''}${esc(s.source_location)} · ${esc(s.segment_id)}</small><p>${esc(s.segment_text)}</p></article>`).join('');
}
function renderTasks() {
  $('#task-count').textContent='Nhiệm vụ ('+view.tasks.length+')';
  $('#task-list').innerHTML=view.tasks.map((t,i)=>`<article class="task-card ${t.task_id===selected?'active':''}">${central()?`<input type="checkbox" class="task-check" value="${esc(t.task_id)}" aria-label="Chọn nhiệm vụ ${i+1}">`:''}<button class="task-open" data-task="${esc(t.task_id)}">${esc(t.fields.task_text)}<span>${badge(labels[t.extraction_status]||t.extraction_status,t.extraction_status==='reviewed'?'ok':'warn')} ${t.assignment?badge(labels[t.assignment.status]||t.assignment.status):''}</span></button></article>`).join('') || '<div class="empty"><h3>Chưa có nhiệm vụ</h3><p>Đọc nguồn để kiểm tra máy có bỏ sót công việc hay không.</p></div>';
  renderEditor();
}
const fieldNames={task_text:'Nội dung nhiệm vụ',source_actor:'Chủ thể được nêu trong nguồn',actor_role:'Vai trò trong nguồn',deadline_raw:'Thời hạn nguyên văn',deadline_iso:'Ngày chuẩn hóa',deliverable:'Sản phẩm được yêu cầu'};
function renderEditor() {
  const task=view.tasks.find(t=>t.task_id===selected), editor=$('#editor');
  if(!task){editor.innerHTML='<p class="muted">Chọn đoạn nguồn để thêm nhiệm vụ bị bỏ sót.</p>';return;}
  const decision=task.routing_decision, suggestion=task.routing_suggestion;
  let html=`<h2>Kiểm tra nhiệm vụ</h2><p class="muted small">${esc(task.task_id)}</p>`;
  if(central()) {
    html+=`<label>${fieldNames.task_text}<textarea id="field-task_text" rows="4">${esc(task.fields.task_text)}</textarea></label><div class="field-grid">`;
    for(const k of Object.keys(fieldNames).filter(k=>k!=='task_text')) html+=`<label>${fieldNames[k]}<input id="field-${k}" ${k==='deadline_iso'?'type="date"':''} value="${esc(task.fields[k])}"></label>`;
    html+=`</div><label>Segment nguồn (cách nhau bằng dấu ;)<textarea id="source-ids" rows="2">${esc(task.member_segment_ids.join(';'))}</textarea></label><p class="muted small">Chủ thể trong văn bản và phòng xử lý nội bộ là hai thông tin riêng. Chỉ điền trường có căn cứ.</p><label>Lý do thao tác<textarea id="rationale" placeholder="Ghi căn cứ sau khi đối chiếu nguồn…"></textarea></label><div class="actions"><button class="primary task-action" data-action="confirm">Xác nhận trường</button><button class="subtle task-action" data-action="edit">Lưu sửa</button><button class="subtle" id="split-task">Tách nhiệm vụ</button><button class="danger task-action" data-action="delete">Loại đề xuất</button></div>`;
  } else {
    html+='<div class="read-fields">'+Object.entries(fieldNames).map(([k,label])=>`<p><strong>${label}</strong><br>${esc(task.fields[k]||'Chưa xác định')}</p>`).join('')+'</div>';
  }
  html+='<hr><h2>Phân luồng theo nhiệm vụ</h2>';
  if(decision) html+=`<p>${badge(decision.action==='provisional'?'Lựa chọn tạm':decision.action==='confirmed'?'Đã xác nhận phòng':'Từ chối gợi ý',decision.action==='confirmed'?'ok':'warn')} <strong>${esc(unitName(decision.final_unit||decision.provisional_unit))}</strong></p><p class="muted small">${esc(decision.rationale)}</p>`;
  if(central()) html+=`<label>Thời điểm áp dụng<input id="routing-date" type="date" value="${esc(suggestion?.routing_as_of||'')}"></label><button class="subtle task-action" data-action="suggest_route" ${task.extraction_status!=='reviewed'?'disabled':''}>Tạo gợi ý phòng</button>`;
  if(suggestion) {
    html+=`<p class="muted small">${suggestion.abstain?'Máy chưa đưa ra phòng chính thức.':'Ứng viên cần người có thẩm quyền xác nhận.'} Điểm là số cụm từ khớp, không phải xác suất.</p>`;
    html+=suggestion.candidates.map(c=>`<div class="candidate"><strong>${esc(c.unit_name)}</strong><p>Điểm ${c.score} · ${esc(c.matched_keywords.join(', '))}</p><small>${esc(c.authority_source)}</small></div>`).join('')||'<p class="muted">Không có ứng viên đủ căn cứ.</p>';
    html+=(suggestion.excluded_candidates||[]).map(c=>`<p class="muted small"><strong>Ngoài phạm vi tài liệu của ${esc(unitName(c.unit_id))}:</strong> ${esc(c.matched_exclusions.join(', '))}<br>${esc(c.source_basis)}</p>`).join('');
    html+=(suggestion.review_triggers||[]).map(r=>`<div class="candidate"><strong>Cần rà chủ trì và phối hợp</strong><p>${esc(r.review_note)}</p><small>${esc(r.source_basis)}</small></div>`).join('');
    if(central()) html+=`<label>Phòng được người duyệt lựa chọn<select id="route-unit"><option value="">Từ chối gợi ý / chưa đủ căn cứ</option>${view.units.map(u=>`<option value="${esc(u.unit_id)}" ${u.unit_id===(decision?.final_unit||decision?.provisional_unit)?'selected':''}>${esc(u.unit_name)}</option>`).join('')}</select></label><button class="primary task-action" data-action="decide_route">${suggestion.preview_only?'Lưu lựa chọn tạm':'Xác nhận quyết định phòng'}</button>`;
  }
  const finalUnit=decision?.final_unit;
  html+='<hr><h2>Giao việc & tiến độ</h2>';
  if(!finalUnit) html+='<p class="muted small">Cần quyết định phòng chính thức trước khi giao chuyên viên.</p>';
  if(finalUnit && ['admin','clerk','manager'].includes(user.role)) {
    const staff=people.filter(p=>p.role==='staff'&&p.unit_id===finalUnit);
    html+=`<label>Chuyên viên xử lý<select id="assignee"><option value="">Chọn chuyên viên cùng phòng</option>${staff.map(p=>`<option value="${p.id}">${esc(p.display_name)}</option>`).join('')}</select></label><label>Lý do giao việc<textarea id="assign-reason"></textarea></label><button class="subtle" id="assign-task">Giao nhiệm vụ</button>`;
  }
  if(task.assignment) {
    const a=task.assignment;
    html+=`<p><strong>${esc(a.display_name)}</strong> · ${badge(labels[a.status])}</p><p class="muted small">${esc(a.note)}</p>`;
    let next={assigned:['in_progress'],in_progress:['submitted'],returned:['in_progress'],submitted:user.role==='staff'?[]:['completed','returned'],completed:[]}[a.status]||[];
    if(next.length) html+=`<label>Ghi chú kết quả / tiến độ<textarea id="progress-note"></textarea></label><div class="actions">${next.map(n=>`<button class="subtle progress-action" data-status="${n}">${esc({in_progress:'Bắt đầu xử lý',submitted:'Gửi nghiệm thu',completed:'Nghiệm thu',returned:'Yêu cầu bổ sung'}[n])}</button>`).join('')}</div>`;
  }
  editor.innerHTML=html;
}
function unitName(id) { return view?.units.find(u=>u.unit_id===id)?.unit_name||units.find(u=>u.unit_id===id)?.unit_name||id||''; }
function reason() { const text=$('#rationale')?.value.trim();if(!text)throw new Error('Nhập lý do thao tác sau khi xem nguồn.');return text; }
function fieldValues() {return Object.fromEntries(Object.keys(fieldNames).map(k=>[k,$('#field-'+k).value]));}
async function taskAction(action, extra={}) {
  const task=view.tasks.find(t=>t.task_id===selected);
  const payload={revision:view.revision,action,task_id:selected,rationale:reason(),...extra};
  if(['edit','confirm'].includes(action)){payload.fields=fieldValues();payload.segment_ids=$('#source-ids').value.split(';').map(s=>s.trim()).filter(Boolean);}
  if(action==='delete')payload.task_ids=[selected];
  if(action==='suggest_route')payload.as_of=$('#routing-date').value;
  if(action==='decide_route')payload.unit_id=$('#route-unit').value;
  view=await post('/sessions/'+view.session_id+'/actions',payload);
  if(!view.tasks.some(t=>t.task_id===selected))selected=view.tasks[0]?.task_id||'';
  renderSources();renderTasks();toast('Đã lưu thay đổi và nhật ký.');
}
async function refreshDetail(){const sid=view.session_id;view=await api('/sessions/'+sid);renderDetail();}
async function showUsers(){people=await api('/users');$('#user-list').innerHTML=people.map(p=>`<div class="user-row"><div><strong>${esc(p.display_name)}</strong><small>${esc(p.username)}${p.unit_id?' · '+esc(unitName(p.unit_id)):''}</small></div>${badge(roles[p.role])}</div>`).join('');$('#user-unit').innerHTML='<option value="">Không thuộc phòng</option>'+units.map(u=>`<option value="${esc(u.unit_id)}">${esc(u.unit_name)}</option>`).join('');page('users');}
$('#login-form').addEventListener('submit',async e=>{e.preventDefault();const b=$('#login-button');b.disabled=true;$('#auth-error').textContent='';try{await enter(await post(needsSetup?'/setup':'/login',Object.fromEntries(new FormData(e.target))));e.target.reset();}catch(err){$('#auth-error').textContent=err.message;}finally{b.disabled=false;}});
$('#logout').onclick=()=>busy($('#logout'),async()=>{await post('/logout',{});location.reload();});
document.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>busy(b,async()=>{if(b.dataset.page==='users')await showUsers();else {page('documents');await reload();}}));
$('#search').oninput=renderSessions;$('#refresh').onclick=()=>busy($('#refresh'),reload);
$('#sessions').onclick=e=>{const b=e.target.closest('.open-session');if(b)busy(b,()=>openSession(b.dataset.sid));};
$('#back').onclick=()=>busy($('#back'),async()=>{page('documents');await reload();});
$('#task-list').onclick=e=>{const b=e.target.closest('.task-open');if(b){selected=b.dataset.task;renderSources();renderTasks();}};
function toggleSegment(node){const id=node.dataset.segment;if(!central())return;selectedSegments.has(id)?selectedSegments.delete(id):selectedSegments.add(id);renderSources();}
$('#source-segments').onclick=e=>{const n=e.target.closest('.segment');if(n)toggleSegment(n);};
$('#source-segments').onkeydown=e=>{if(e.key==='Enter'||e.key===' '){const n=e.target.closest('.segment');if(n){e.preventDefault();toggleSegment(n);}}};
$('#show-pdf').onclick=()=>{ $('#source-frame').src=$('#source-link').href;$('#source-frame').hidden=false;$('#source-segments').hidden=true;$('#show-pdf').classList.add('active');$('#show-text').classList.remove('active'); };
$('#show-text').onclick=()=>{$('#source-frame').hidden=true;$('#source-segments').hidden=false;$('#show-text').classList.add('active');$('#show-pdf').classList.remove('active');};
$('#editor').onclick=e=>{const b=e.target.closest('button');if(!b)return;busy(b,async()=>{
  if(b.classList.contains('task-action')) await taskAction(b.dataset.action);
  if(b.id==='split-task'){const text=prompt('Mỗi dòng là một nhiệm vụ sau khi tách:',$('#field-task_text').value);if(text!==null)await taskAction('split',{texts:text.split('\n').map(s=>s.trim()).filter(Boolean)});}
  if(b.id==='assign-task'){const id=Number($('#assignee').value);if(!id)throw new Error('Chọn chuyên viên xử lý.');await post(`/sessions/${view.session_id}/tasks/${selected}/assign`,{revision:view.revision,assignment_version:view.tasks.find(t=>t.task_id===selected).assignment?.version||0,user_id:id,rationale:$('#assign-reason').value});await refreshDetail();toast('Đã giao nhiệm vụ.');}
  if(b.classList.contains('progress-action')){const a=view.tasks.find(t=>t.task_id===selected).assignment;await post(`/sessions/${view.session_id}/tasks/${selected}/progress`,{version:a.version,status:b.dataset.status,note:$('#progress-note').value});await refreshDetail();toast('Đã cập nhật tiến độ.');}
});};
$('#add-task').onclick=()=>busy($('#add-task'),async()=>{if(!selectedSegments.size)throw new Error('Chọn ít nhất một đoạn nguồn ở cột trái.');const text=prompt('Nội dung nhiệm vụ bổ sung:',view.segments.filter(s=>selectedSegments.has(s.segment_id)).map(s=>s.segment_text).join('\n'));if(text===null)return;const why=prompt('Lý do thêm nhiệm vụ sau khi xem nguồn:');if(!why)return;view=await post('/sessions/'+view.session_id+'/actions',{revision:view.revision,action:'add',texts:[text],segment_ids:[...selectedSegments],rationale:why});selected=view.tasks.at(-1)?.task_id||'';selectedSegments.clear();renderDetail();toast('Đã thêm nhiệm vụ để duyệt.');});
$('#merge-tasks').onclick=()=>busy($('#merge-tasks'),async()=>{const ids=[...document.querySelectorAll('.task-check:checked')].map(n=>n.value);if(ids.length<2)throw new Error('Chọn ít nhất hai nhiệm vụ cần gộp.');const text=prompt('Nội dung nhiệm vụ sau khi gộp:',view.tasks.filter(t=>ids.includes(t.task_id)).map(t=>t.fields.task_text).join('\n'));if(text===null)return;await taskAction('merge',{task_ids:ids,texts:[text]});});
$('#load-audit').onclick=()=>busy($('#load-audit'),async()=>{const data=await api('/sessions/'+view.session_id+'/audit');const rows=[...data.task_events.map(e=>({utc:e.utc,who:e.reviewer_id,action:e.action,detail:e.task_ids.join(', ')})),...data.workflow_events.map(e=>({utc:e.utc,who:e.display_name,action:e.action,detail:e.detail}))].sort((a,b)=>b.utc.localeCompare(a.utc));$('#audit').innerHTML=rows.map(e=>`<div class="audit-entry"><strong>${esc(e.action)}</strong> · ${esc(e.who)}<small>${esc(new Date(e.utc).toLocaleString('vi-VN'))} · ${esc(e.detail)}</small></div>`).join('')||'Chưa có thao tác xử lý.';});
$('#new-document').onclick=()=>busy($('#new-document'),async()=>{const docs=await api('/documents');$('#document-select').innerHTML=docs.map(d=>`<option value="${esc(d.document_id)}">${esc(d.title)}</option>`).join('');$('#intake-error').textContent='';$('#intake').showModal();});
$('#close-intake').onclick=()=>$('#intake').close();
$('#intake-mode').onchange=()=>{const upload=$('#intake-mode').value==='upload';$('#upload-fields').hidden=!upload;$('#corpus-fields').hidden=upload;};
$('#intake-form').onsubmit=async e=>{e.preventDefault();const b=e.submitter;b.disabled=true;$('#intake-error').textContent='';try{let data;if($('#intake-mode').value==='upload'){const f=$('#upload-file').files[0];if(!f||f.size>20000000)throw new Error('Chọn tài liệu tối đa 20 MB.');const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(new Error('Không đọc được file.'));reader.readAsDataURL(f);});data=await post('/uploads',{filename:f.name,content_base64:encoded,ocr:$('#ocr').checked,preview_draft:$('#draft').checked});}else data=await post('/sessions',{document_id:$('#document-select').value,preview_draft:$('#draft').checked});$('#intake').close();await openSession(data.session_id);toast('Đã tạo phiên đề xuất. Hãy đối chiếu với nguồn.');}catch(err){$('#intake-error').textContent=err.message;}finally{b.disabled=false;}};
$('#user-form').onsubmit=e=>{e.preventDefault();busy(e.submitter,async()=>{await post('/users',Object.fromEntries(new FormData(e.target)));e.target.reset();await showUsers();toast('Đã cấp tài khoản.');});};
(async()=>{try{const setup=await api('/setup');needsSetup=setup.needs_setup;if(needsSetup){$('#auth-title').textContent='Tạo quản trị đầu tiên';$('#auth-hint').textContent='Đặt tài khoản để quản lý cổng xử lý trên máy này.';$('#login-button').textContent='Tạo tài khoản & bắt đầu';$('#login-form [name=password]').autocomplete='new-password';}else{try{await enter(await api('/me'));}catch(e){if(user)toast(e.message,true);}}}catch(e){$('#auth-error').textContent=e.message;}})();
