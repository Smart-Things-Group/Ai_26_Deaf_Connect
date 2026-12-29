// Mô tả triệu chứng (bản ghép vào ứng dụng của experiments/symptom_spike). Mở từ Trang chủ, vào thẳng bước chọn vị trí;
// kết thúc phiên thì xoá hết và về lại bước chọn vị trí cho người tiếp theo; về Trang chủ bằng logo. Nội dung chỉ ở trong bộ nhớ của trang; giọng đọc là giọng trên máy chủ, không qua Internet.
import {body,face,belly,mark} from './symptom_body.js';
import icons from './symptom_icons.js';
// Mở từ iPad bệnh nhân trong phiên khám (/ky-hieu, 22-12-2026): về lại /ky-hieu và gửi được danh sách cho bác sĩ.
const PATIENT=(()=>{try{return sessionStorage.getItem('dcv_role')==='patient';}catch{return false;}})();
const HOME=PATIENT?'/ky-hieu':'/'+location.search+location.hash;
const consult=PATIENT&&window.DcvConsult?window.DcvConsult.createClient({role:'patient',storage:sessionStorage,fetch:(u,o)=>fetch(u,o)}):null;
const app = document.querySelector('#app');
const esc = s => String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let catalog, page='home', view='front', draft={}, items=[], editing=-1, audio=null, objectURL=null, request=null, speechEpoch=0, statusTimer;
let listPage=0, reading=-1, voiceReady=null, returnFromEnd='home', deleted=null;
// heard: đã đọc trọn danh sách trên màn cho nhân viên xem, kết thúc không cần hỏi lại. leaving: hộp hỏi mở từ logo (về Trang chủ).
let heard=false, leaving=false;
// 23-12: trên máy tính bảng bệnh nhân, nút kết thúc là "Về phiên khám" (không trùng nút Kết thúc phiên của bác sĩ).
// sentList: danh sách đã gửi bác sĩ; còn đúng danh sách đó thì về /ky-hieu không cần hỏi.
const END_LABEL=PATIENT?'Về phiên khám':'Kết thúc phiên';
let sentList=null;
// Trong phiên trò chuyện: xác nhận triệu chứng là gửi luôn cho bác sĩ, không qua màn danh sách và màn đưa cho người khác xem (29-12).
const inRoom=()=>!!(consult&&consult.hasRoom());
let sending=false,leaveTimer;
// Set while one answer is being changed from the review screen: {page, draft before the change}.
let change=null;
// Phóng to trên hình: '' cả người, 'face' khuôn mặt, 'belly' vùng bụng.
let zoom='';
const pageSize=()=>window.innerWidth<720?1:2;
const lastPage=()=>Math.max(0,Math.ceil(items.length/pageSize())-1);
function pager(){return items.length>pageSize()?`<nav class="pager" aria-label="Chuyển trang">${button('Trước','list-prev','',listPage===0?'disabled':'')}<span>${listPage+1} / ${lastPage()+1}</span>${button('Sau','list-next','',listPage>=lastPage()?'disabled':'')}</nav>`:'';}
const icon = (name,badge) => `<span class="icon" aria-hidden="true"><svg viewBox="0 0 48 48">${icons[name]||''}</svg>${mark(badge)}</span>`;
// Hình động ký hiệu cho triệu chứng vùng bụng (DCV-104, chủ dự án duyệt 28-12), cắt từ video từ điển bằng
// server/tools/build_sign_clips.py. Vùng có trong bảng này chỉ hiện triệu chứng đã có hình; đầy hơi, ợ nóng, chán ăn,
// có cục ở bụng chưa tìm được video nên tạm ẩn (vẫn còn trong danh mục), người dùng vào "Không có ở đây" để gõ chữ.
const CLIPS={abdomen:{pain:'bung_dau',nausea:'bung_buon_non',vomit:'bung_non_oi',diarrhea:'bung_tieu_chay',constipation:'bung_tao_bon'}};
// Ký hiệu của từng ý ở bước hỏi thêm (29-12): chạm ý nào thì khung bên cạnh ký ý đó. Mỗi bước là "tệp|chữ|giây";
// "~" là hình minh hoạ (từ điển chưa có ký hiệu, server/tools/build_symptom_drawings.py). Ý nhiều ký hiệu xếp theo thứ tự NNKH:
// hoàn cảnh hoặc thời gian trước, triệu chứng, rồi mức độ; phủ định sau cùng. Chưa có người thạo VSL duyệt.
const PAIN='bung_dau|Đau bụng|2.4',MORE='nhieu_hon|Nhiều hơn|2.3',TOILET='di_ve_sinh|Đi vệ sinh|1.9',BLOOD='mau|Máu|2.4';
const SIGNS={abdomen:{
  pain:{kinds:[['dau_tung_con|Đau từng cơn|3.7'],['~am_i|Đau âm ỉ|4'],['dau_nhoi|Đau nhói|2.8'],['dau_nong_rat|Đau nóng rát|2.7'],['~tuc_nang|Tức, nặng|2.4']],
    facts:[['an|Ăn|2.4',PAIN,MORE],['doi|Đói|1.9',PAIN,MORE],['an_vao|Ấn vào|2.3',PAIN,MORE],[PAIN,'dau_dot_ngot|Đột ngột|2.6']]},
  nausea:{kinds:[],facts:[['~khong_an|Không ăn được|3'],['mang_thai|Mang thai?|2.5']]},
  vomit:{kinds:[['do_an|Đồ ăn|2.3'],['~nuoc|Nước|2'],['~vang_xanh|Màu vàng hoặc xanh|3'],[BLOOD]],facts:[['~uong_nuoc|Uống nước|2.6','bung_non_oi|Nôn|2.4']]},
  diarrhea:{kinds:[['~long_nuoc|Lỏng như nước|2.2'],['nhay|Nhầy|3.7'],[BLOOD],['mau_den|Màu đen|1.9']],facts:[['ca_ngay|Cả ngày|2',TOILET,'lien_tuc|Liên tục|2.2'],['khat|Khát|1.9','met|Mệt|2.4']]},
  constipation:{kinds:[[TOILET,'kho_khan|Khó khăn|1.9'],[TOILET,'dau|Đau|1.8'],['~phan_cung|Phân cứng|2.4'],[TOILET,BLOOD]],facts:[['~nhieu_ngay|Nhiều ngày|3.6',TOILET,'khong_co|Không có|2.2']]}
}};
const stepOf=t=>{const [file,label,seconds]=t.split('|');return {src:file[0]==='~'?`/web/hinh_${file.slice(1)}.svg`:`/web/clip_${file}.webp`,label,ms:seconds*1000};};
const signsOf=(d,key,i)=>(SIGNS[d.region]?.[d.symptom]?.[key]?.[i]||[]).map(stepOf);
// Triệu chứng chính; all: kèm mọi ý đã chọn, theo đúng thứ tự câu ở màn xem lại.
function told(d,all){
  const main=clipOf(d.region,d.symptom);if(!main)return [];
  const list=[{src:`/web/clip_${main}.webp`,label:symptom(d).label,ms:2600}];
  if(all)for(const key of ['kinds','facts'])for(const i of d[key]||[])list.push(...signsOf(d,key,i));
  return list.filter((x,n)=>!n||x.src!==list[n-1].src);
}
const signer=()=>`<div class="signer"><img class="clip" id="sign-clip" alt=""><ol id="sign-words" class="sign-words" aria-live="polite"></ol></div>`;
let signTurn=0,shown=null;const clipData=new Map(),signURLs=[];
// Tải trước, và mỗi lần chiếu dùng một địa chỉ mới để hình động chạy lại từ đầu.
const loadClip=src=>{if(!clipData.has(src))clipData.set(src,fetch(src).then(r=>{if(!r.ok)throw Error();return r.blob();}).catch(()=>{clipData.delete(src);return null;}));return clipData.get(src);};
async function showSigns(list){
  const turn=++signTurn,img=app.querySelector('#sign-clip'),words=app.querySelector('#sign-words');
  if(!img||!list.length)return;
  words.innerHTML=list.length>1?list.map(x=>`<li>${esc(x.label)}</li>`).join(''):`<li class="now">${esc(list[0].label)}</li>`;
  const data=await Promise.all(list.map(x=>loadClip(x.src)));
  for(let n=0;turn===signTurn;n=(n+1)%list.length){
    if(!img.isConnected)return;
    const old=signURLs.splice(0);
    img.src=data[n]?signURLs[signURLs.push(URL.createObjectURL(data[n]))-1]:list[n].src;old.forEach(u=>URL.revokeObjectURL(u));
    if(list.length<2)return;
    [...words.children].forEach((li,k)=>li.classList.toggle('now',k===n));
    await new Promise(done=>setTimeout(done,list[n].ms+(n===list.length-1?700:0)));
  }
}
const clipOf=(id,s)=>CLIPS[id]?.[s];
const clip=name=>`<img class="clip" src="/web/clip_${name}.webp" alt="">`;
const choices=id=>region(id).symptoms.filter(s=>!CLIPS[id]||clipOf(id,s.id));
const region = id => catalog.regions.find(r=>r.id===id);
const FACE=['head','face','eye','ear','nose','mouth'];
const symptom = d => region(d.region)?.symptoms.find(s=>s.id===d.symptom);
const upper = t => t.charAt(0).toUpperCase()+t.slice(1);
const SIDES={right:'phải',left:'trái'};
// "vai phải", "hai vai", "bụng": cụm từ đặt trong câu.
function phrase(d){const r=region(d.region);return r.pair?(d.part==='both'?'hai '+r.phrase:`${r.phrase}${SIDES[d.part]?' '+SIDES[d.part]:''}`):r.phrase;}
function where(d){const r=region(d.region),p=r.parts?.find(x=>x.id===d.part);return p?p.at:'ở '+phrase(d);}
function place(d){const r=region(d.region);return r.parts?.find(x=>x.id===d.part)?.label||(r.pair&&d.part?upper(phrase(d)):r.label);}
const placed = d => !!d.region&&!((region(d.region).pair||region(d.region).parts)&&!d.part);
const nameOf = (id,part) => esc(place({region:id,part}));
function message(text){clearTimeout(statusTimer);document.querySelector('#status').textContent=text;if(text)statusTimer=setTimeout(()=>message(''),8000);}
function stopSpeech(notify=false){speechEpoch++;reading=-1;request?.abort();request=null;if(audio){audio.pause();audio.src='';audio=null;}if(objectURL){URL.revokeObjectURL(objectURL);objectURL=null;}if(notify)message('Đã dừng phát.');}
function sentence(item){
  const at=item.region==='unknown'?'':' '+where(item);
  if(item.custom) return `${item.custom}${/[.!?]$/.test(item.custom)?'':'.'}${at?` Vị trí tôi chọn: ${place(item).toLowerCase()}.`:''}`;
  if(item.help) return `Tôi chưa biết mô tả${at?` vấn đề${at}`:''}. Tôi cần nhân viên hỗ trợ giao tiếp.`;
  const s=symptom(item),r=phrase(item),kinds=(item.kinds||[]).map(i=>s.ask.options[i].text);
  return [s.say.replace('{R}',upper(r)).replace('{r}',r).replace('{at}',at.trim()),kinds.length?`${s.ask.lead} ${kinds.join(', ')}.`:'',...(item.facts||[]).map(i=>s.facts[i])].filter(Boolean).join(' ');
}
function title(item){return `${place(item)} · ${item.custom?'Mô tả của tôi':item.help?'Nhờ hỗ trợ':symptom(item).label}`;}
function navigate(next){
  if(next==='home'){stopSpeech();items=[];draft={};location.replace(HOME);return;}
  clearTimeout(leaveTimer);
  stopSpeech();message('');deleted=null;heard=false;shown=null;if(next==='review')change=null;
  if(next==='details'){told(draft).forEach(x=>loadClip(x.src));for(const key of ['kinds','facts'])(SIGNS[draft.region]?.[draft.symptom]?.[key]||[]).flat().forEach(t=>loadClip(stepOf(t).src));}
  page=next;render();(app.querySelector('textarea')||app).focus();app.scrollTop=0;
  // One extra history entry lets the device Back button go back one step instead of leaving the page.
  if(page!=='home'&&!history.state?.symptom)history.pushState({symptom:true},'');
}
function begin(){draft={};editing=-1;change=null;view='front';zoom='';navigate('region');}
function end(){
  if(leaving)return navigate('home');
  items=[];listPage=0;returnFromEnd='home';
  begin();message('Đã xóa phiên trước. Sẵn sàng cho phiên mới.');
}
function confirmEnd(home=false){if(page==='end-confirm')return;leaving=home;returnFromEnd=page;navigate('end-confirm');}
function finish(){
  if(PATIENT)return sentList!==null&&sentList===JSON.stringify(items)&&!draft.region?navigate('home'):confirmEnd(true);
  if(page==='present'&&heard){leaving=false;end();}else confirmEnd();
}
function goBack(){
  if(page==='home')return;
  if(page==='end-confirm')return navigate(returnFromEnd);
  if(page==='sent')return navigate('home');
  if(page==='list')return confirmEnd();
  if(page==='region'&&zoom){zoom='';if(!change)draft=draft.custom||draft.help?draft:{};return navigate('region');}
  if(change&&(page===change.page||page==='region')){draft=change.draft;return navigate('review');}
  if(page==='review'&&editing>=0){draft={};editing=-1;return navigate('list');}
  navigate({region:items.length?'list':'home','region-names':'region',symptom:'region',alternatives:'symptom',custom:'alternatives',help:'alternatives',details:'symptom',present:'list',review:draft.custom?'custom':draft.help?'help':'details'}[page]);
}
function setRegion(id,part){
  // Đổi bên hoặc đổi ô bụng thì giữ nguyên phần đã trả lời; đổi sang bộ phận khác thì triệu chứng cũng khác.
  if(draft.region===id)draft={...draft,part:part||draft.part};
  else draft=draft.custom?{region:id,part,custom:draft.custom}:draft.help?{region:id,part,help:true}:{region:id,part};
}
// Chạm đầu hoặc bụng trên hình cả người thì phóng to để chọn đúng chỗ.
function tap(id,part){
  if(!zoom&&view==='front'&&id==='head'&&region('face')){zoom='face';return;}
  if(id==='abdomen'&&!part)zoom='belly';
  setRegion(id,part);
}
function showRegion(d){const r=region(d.region);view=!r?'front':r.views.includes(view)?view:r.views[0]||'front';zoom=r?.parts?'belly':view==='front'&&FACE.includes(r?.id)?'face':'';}
function setPart(part){draft={...draft,part};}
function afterRegion(){if(!placed(draft))return;navigate(change&&(draft.custom||draft.help||draft.symptom)?'review':'symptom');}
function step(n){
  const answers=n===3?[]:[draft.region&&place(draft),draft.symptom&&symptom(draft).label];
  return `<ol class="steps">${['Vị trí','Triệu chứng','Mô tả thêm','Xác nhận'].map((x,i)=>{
    const text=`<span>${i+1}. ${x}</span><strong>${i<n&&answers[i]?'✓ '+esc(answers[i]):''}</strong>`;
    return `<li class="${i===n?'active':i<n?'done':''}" ${i===n?'aria-current="step"':''}>${i<n&&n<3&&answers[i]?`<button data-action="${['region','symptom'][i]}" aria-label="Quay lại bước ${x}: ${esc(answers[i])}">${text}</button>`:`<div>${text}</div>`}</li>`;}).join('')}</ol>`;
}
// Mỗi nút có một biểu tượng (DCV-105, icons.css); nút đi tới thì mũi tên ở cuối.
const ICONS={back:'arrow-left',unzoom:'zoom-out','region-names':'list',front:'smile','back-view':'refresh-ccw','after-region':'arrow-right',review:'arrow-right','custom-review':'arrow-right','help-review':'plus',
  custom:'keyboard',help:'hand-helping',save:'check','save-send':'send','save-more':'plus',more:'plus',undo:'undo-2',begin:'plus',present:'presentation',stop:'square',speak:'volume-2','send-doctor':'send',finish:'log-out',end:'trash-2','list-prev':'chevron-left','list-next':'chevron-right'};
function button(text,action,cls='',extra=''){const ic=ICONS[action];return `<button class="${cls}" data-action="${action}" data-ic="${ic}" ${/-right$/.test(ic)?'data-ic-end':''} ${extra}>${text}</button>`;}
function dock(actions='',back=true){return `<nav class="step-dock" aria-label="Điều hướng bước">${back?button('Quay lại','back','back quiet'):''}<div class="actions">${actions}</div></nav>`;}
function picks(){
  const r=region(draft.region),chip=(id,text)=>`<button data-pick="${id}" aria-pressed="${draft.part===id}">${draft.part===id?'✓ ':''}${esc(text)}</button>`;
  if(r?.pair)return `<div class="picks" role="group" aria-label="Chọn bên">${['right','left','both'].map(id=>chip(id,upper(phrase({region:r.id,part:id})))).join('')}</div>`;
  const text=draft.region&&placed(draft)?'✓ '+esc(place(draft)):zoom==='belly'?'Chạm vào chỗ khó chịu':'Chưa chọn vị trí';
  return `<p class="chosen-label ${draft.region&&placed(draft)?'':'none'}">${text}</p>`;
}
const screens={
  home:()=>'',
  region(){
    const art=zoom==='face'?face(draft,nameOf):zoom==='belly'?belly(draft,nameOf):body(view,draft,nameOf);
    const head=zoom==='face'?'Chỗ nào trên đầu, mặt?':zoom==='belly'?'Chỗ nào trên bụng?':'Bạn thấy khó chịu ở đâu?';
    const bar=zoom?`<div class="region-tools two">${button('Cả người','unzoom')}${zoom==='belly'?`<button data-pick="all" data-ic="maximize" aria-pressed="${draft.part==='all'}">Khắp bụng</button>`:button('Chọn theo tên','region-names')}</div>`
      :`<div class="toggle">${button('Mặt trước','front','',`aria-pressed="${view==='front'}"`)}${button('Mặt sau','back-view','',`aria-pressed="${view==='back'}"`)}</div>`;
    const tools=zoom?'':`<div class="region-tools">${['whole','unknown'].map(id=>`<button data-region="${id}" data-ic="${id==='whole'?'person-standing':'circle-question-mark'}" class="${draft.region===id?'selected':''}" aria-pressed="${draft.region===id}">${region(id).label}</button>`).join('')}${button('Chọn theo tên','region-names')}</div>`;
    return `${step(0)}<div class="map-layout"><section class="panel map-panel">${art}</section><div class="map-side"><h1>${head}</h1><p class="muted">Chạm vào hình hoặc vào chữ. Trái / phải là bên của bạn.</p>${bar}${picks()}${tools}</div></div>${dock(button('Tiếp tục','after-region','primary',placed(draft)?'':'disabled'))}`;
  },
  'region-names':()=>`${step(0)}<h1>Chọn tên vùng cơ thể</h1><div class="regions">${catalog.regions.filter(r=>r.views.length).map(r=>`<button class="${draft.region===r.id?'selected':''}" data-name="${r.id}" aria-pressed="${draft.region===r.id}">${r.label}</button>`).join('')}</div>${dock()}`,
  symptom:()=>`${step(1)}<h1>${draft.region==='unknown'||draft.region==='whole'?'Bạn đang cảm thấy gì?':CLIPS[draft.region]?`${esc(region(draft.region).label)} bạn bị làm sao?`:`${esc(place(draft))}: bạn bị gì?`}</h1><div class="cards ${CLIPS[draft.region]?'clips':''}">${choices(draft.region).map(s=>`<button class="symptom-card ${draft.symptom===s.id?'selected':''}" data-symptom="${s.id}" aria-pressed="${draft.symptom===s.id}">${clipOf(draft.region,s.id)?clip(clipOf(draft.region,s.id)):icon(s.icon,s.mark)}<strong>${esc(s.label)}</strong></button>`).join('')}<button class="symptom-card other" data-action="alternatives" data-ic="keyboard"><strong>Không có ở đây</strong>${CLIPS[draft.region]?'<span>Gõ chữ hoặc nhờ hỗ trợ</span>':''}</button></div>${dock()}`,
  alternatives:()=>`${step(1)}<h1>Bạn muốn mô tả cách khác?</h1><div class="options">${button('Tôi muốn nhập chữ','custom','option')}${button('Tôi chưa biết mô tả','help','option')}</div>${dock()}`,
  details(){
    const s=symptom(draft),group=(key,q,list)=>list.length?`<section class="ask"><h2>${esc(q)}</h2><div class="chips ${key}">${list.map((t,i)=>{const on=(draft[key]||[]).includes(i);return `<button class="chip" data-toggle="${key}:${i}" aria-pressed="${on}"><span class="check" aria-hidden="true">${on?'✓':''}</span>${esc(t)}</button>`;}).join('')}</div></section>`:'';
    const signed=!!clipOf(draft.region,s.id),asks=`<div class="asks">${group('kinds',s.ask?.q||'',(s.ask?.options||[]).map(o=>o.label))}${group('facts','Điều nào đúng với bạn?',s.facts)}</div>`,help='Không có ý đúng thì bấm Xem lại.';
    return `${step(2)}${signed?`<div class="telling">${signer()}<div class="tell-head"><h1>${esc(s.label)}</h1><p class="muted">Chạm một ý để xem ký hiệu. Chọn được nhiều ý. ${help}</p></div>${asks}</div>`:`<div class="chosen-symptom">${icon(s.icon,s.mark)}<h1>${esc(s.label)}</h1><p class="muted">Chọn một hoặc nhiều ý. ${help}</p></div>${asks}`}${dock(button('Xem lại','review','primary'))}`;
  },
  custom:()=>`${step(1)}<h1><label for="custom">Bạn muốn mô tả điều gì?</label></h1><textarea id="custom" maxlength="300" placeholder="Nhập điều bạn muốn nói…">${esc(draft.custom||'')}</textarea>${dock(button('Xem lại','custom-review','primary',(draft.custom||'').trim()?'':'disabled'))}`,
  help:()=>`${step(1)}<h1>Đưa màn hình cho nhân viên</h1><section class="panel"><p class="help-text">Tôi chưa biết mô tả. Xin giúp tôi diễn đạt điều tôi đang cảm thấy.</p><p>Vị trí tôi chọn: <strong>${esc(place(draft))}</strong></p></section><p class="small-note">Màn hình này không gửi thông báo hay gọi nhân viên.</p>${dock(button('Thêm vào danh sách','help-review','primary'))}`,
  review(){
    const row=(label,value,target)=>`<div class="answer"><span>${label}</span><strong>${esc(value)}</strong><button data-change="${target}" data-ic="pencil" aria-label="Đổi ${label.toLowerCase()}">Đổi</button></div>`;
    const rows=draft.custom||draft.help?row('Mô tả',draft.custom?'Tôi tự nhập':'Nhờ hỗ trợ',draft.custom?'custom':'symptom')
      :row('Triệu chứng',symptom(draft).label,'symptom')+row('Mô tả thêm',(n=>n?`${n} ý`:'Không chọn')((draft.kinds||[]).length+(draft.facts||[]).length),'details');
    return `${step(3)}<h1>Đây có đúng ý bạn không?</h1><div class="review-line">${clipOf(draft.region,draft.symptom)?signer():''}<div class="review">${esc(sentence(draft))}</div></div><div class="answers">${row('Vị trí',place(draft),'region')}${rows}</div>${dock(inRoom()?button('Thêm triệu chứng','save-more')+button('Đúng, gửi cho bác sĩ','save-send','primary')
      :button(editing<0?'Đúng, thêm vào danh sách':'Lưu thay đổi','save','primary'))}`;
  },
  list(){
    const start=listPage*pageSize();
    const rows=items.slice(start,start+pageSize()).map((i,j)=>`<article class="item"><span class="number">${start+j+1}</span><div class="text"><h2>${esc(title(i))}</h2><p>${esc(sentence(i))}</p></div><div class="item-actions"><button data-edit="${start+j}" data-ic="pencil" aria-label="Sửa mục ${start+j+1}">Sửa</button><button data-delete="${start+j}" data-ic="trash-2" aria-label="Xóa mục ${start+j+1}">Xóa</button></div></article>`).join('');
    return `<h1>${items.length?'Bạn còn triệu chứng nào khác không?':'Chưa có triệu chứng nào'}</h1><p class="muted">${items.length?`Danh sách của bạn: ${items.length} mục.`:'Thêm một triệu chứng để tiếp tục.'}</p>${items.length?`<section class="panel summary-panel">${rows}</section>`:''}${deleted?`<div class="undo" role="status"><span>Đã xóa “${esc(title(deleted.item))}”.</span>${button('Hoàn tác','undo')}</div>`:''}${pager()}${dock(button('Thêm triệu chứng','begin',items.length?'':'primary')+(!items.length?'':inRoom()?button('Gửi cho bác sĩ','send-doctor','primary'):button('Cho nhân viên xem','present','primary')),false)}`;
  },
  present(){
    const start=listPage*pageSize();
    const state=voiceReady===false?'Giọng đọc chưa sẵn sàng. Hãy đưa màn hình cho nhân viên đọc.':reading>=0?`🔊 Máy đang đọc câu ${reading+1} / ${items.length}`:'Đưa màn hình cho nhân viên xem, hoặc bấm đọc thành tiếng.';
    return `<h1>Điều tôi muốn nói</h1><p class="muted reading-state ${reading>=0?'on':''}">${state}</p><div class="panel presenter">${items.slice(start,start+pageSize()).map((i,j)=>`<p class="${reading===start+j?'reading':''}">${esc(sentence(i))}</p>`).join('')}</div>${pager()}${dock((reading>=0?button('Dừng','stop','primary stop','id="speech"'):button(heard?'Đọc lại':'Đọc toàn bộ','speak',heard?'':'primary',`id="speech" ${voiceReady===false?'disabled':''}`))+button(END_LABEL,'finish',heard&&reading<0?'primary':''))}`;
  },
  // Đã gửi (phiên trò chuyện): đọc to xong thì tự về cuộc trò chuyện để thấy bác sĩ trả lời.
  sent(){
    if(sending)return `<section class="sent"><h1>Đang gửi cho bác sĩ…</h1></section>`;
    return `<section class="sent"><h1><span class="sent-mark" data-ic="check" aria-hidden="true"></span>Đã gửi cho bác sĩ</h1><p class="muted reading-state ${reading>=0?'on':''}">${reading>=0?`Máy đang đọc to${items.length>1?` câu ${reading+1} / ${items.length}`:''}. Đọc xong sẽ về cuộc trò chuyện.`:'Bác sĩ đã thấy triệu chứng của bạn.'}</p><div class="panel presenter">${items.map((i,j)=>`<p class="${reading===j?'reading':''}">${esc(sentence(i))}</p>`).join('')}</div></section>${dock(button('Thêm triệu chứng','more')+button('Về cuộc trò chuyện','finish','primary'),false)}`;
  },
  'end-confirm':()=>`<section class="confirm"><h1>${leaving?(PATIENT?'Về phiên khám?':'Về Trang chủ?'):'Kết thúc phiên này?'}</h1><p>Nội dung đã chọn, bản nháp và âm thanh sẽ được bỏ. Không lưu vào Lịch sử.</p></section>${dock(button('Tiếp tục mô tả','back')+button(leaving?(PATIENT?'Xóa và về phiên khám':'Xóa và về Trang chủ'):'Xóa và kết thúc','end','primary'),false)}`
};
function fit(box,size,min){if(!box)return;do box.style.fontSize=size+'px'; while(box.scrollHeight>box.clientHeight&&(size-=1)>=min);}
function focusKey(){
  const el=document.activeElement;if(!el||el===app||!app.contains(el))return '';
  if(el.id)return '#'+el.id;
  const a=[...el.attributes].find(x=>x.name.startsWith('data-'));return a?`[${a.name}="${a.value}"]:not(.hit)`:'';
}
function render(){
  document.querySelector('#end').hidden=page==='home'||page==='end-confirm';
  const key=app.dataset.page===page?focusKey():'';
  app.dataset.page=page;listPage=Math.min(listPage,lastPage());
  app.innerHTML=screens[page]();
  // Largest text that fits, so nobody has to scroll to read a sentence.
  const small=window.innerWidth<720,tall=!small&&window.innerHeight>window.innerWidth;
  fit(app.querySelector('.presenter'),small?36:tall?64:48,20);fit(app.querySelector('.review'),small?21:tall?34:26,16);
  if(key)(app.querySelector(key)||app).focus();
  signTurn++;
  if(page==='details')showSigns(shown||told(draft));else if(page==='review')showSigns(told(draft,true));
}
// Máy chủ vừa bật cần vài giây nạp giọng: hỏi lại mỗi khi mở màn cho nhân viên xem.
function checkVoice(){fetch('/web/features.json',{cache:'no-store'}).then(r=>r.json()).then(f=>{const was=voiceReady;voiceReady=f.offline_voice;if(page==='present'&&was!==voiceReady)render();}).catch(()=>{});}
// Gửi danh sách cho máy bác sĩ (phiên khám). Mỗi mục: vị trí, loại triệu chứng, câu đầy đủ như màn đọc.
async function sendDoctor(){
  if(!inRoom()||sending)return;
  sending=true;navigate('sent');
  const list=items.slice(0,20).map(i=>({place:place(i).slice(0,120),label:(i.custom?'Mô tả của tôi':i.help?'Nhờ hỗ trợ':symptom(i).label).slice(0,120),text:sentence(i).slice(0,800)}));
  let error=null;
  try{await consult.send('symptoms',{items:list});sentList=JSON.stringify(items);}catch(e){error=e;}
  sending=false;
  if(error){   // giữ danh sách, nút Gửi cho bác sĩ vẫn còn để thử lại
    navigate('list');
    message(error.status===401||error.status===410?'Phiên khám đã kết thúc, chưa gửi được.':'Chưa gửi được cho bác sĩ. Hãy thử lại.');return;
  }
  render();
  // 23-12 (chủ dự án): máy tính bảng đọc to triệu chứng vừa gửi để bác sĩ nghe.
  await speak('Đã gửi cho bác sĩ.');
  if(page==='sent'){clearTimeout(leaveTimer);leaveTimer=setTimeout(()=>{if(page==='sent')navigate('home');},heard?1500:6000);}
}
function keep(){if(editing<0){items.push({...draft});listPage=lastPage();}else items[editing]={...draft};draft={};editing=-1;}
async function speak(note=''){
  stopSpeech();const epoch=speechEpoch;const lines=items.map(sentence);request=new AbortController();const signal=request.signal;
  const show=n=>{reading=n;if(n>=0)listPage=Math.floor(n/pageSize());render();};
  message(note);show(0);
  try{
    for(let n=0;n<lines.length;n++){
      const response=await fetch('/v1/voice/offline',{method:'POST',headers:{'Content-Type':'application/json','X-Requested-With':'DeafConnect'},body:JSON.stringify({text:lines[n]}),signal});
      if(!response.ok)throw Error(response.status===429?'Giọng đọc đang bận. Hãy thử lại.':'Chưa tạo được giọng đọc trên máy.');
      const blob=await response.blob();if(epoch!==speechEpoch)return;
      objectURL=URL.createObjectURL(blob);audio=new Audio(objectURL);if(reading!==n)show(n);
      await new Promise((resolve,reject)=>{audio.onended=resolve;audio.onerror=()=>reject(Error('Không phát được âm thanh.'));signal.addEventListener('abort',resolve,{once:true});audio.play().catch(()=>reject(Error('Trình duyệt chưa cho phát tiếng. Bấm Đọc toàn bộ để thử lại.')));});
      if(epoch!==speechEpoch)return;URL.revokeObjectURL(objectURL);objectURL=null;audio=null;
    }
    if(epoch===speechEpoch){heard=true;show(-1);message(note?note+' Đã đọc to.':'Đã đọc xong. Bạn có thể đọc lại hoặc kết thúc phiên.');}
  }catch(e){if(epoch===speechEpoch&&e.name!=='AbortError'){stopSpeech();render();message((note?note+' ':'')+e.message+' Chữ vẫn hiển thị.');}}
}
app.addEventListener('input',e=>{if(e.target.id==='custom'){draft.custom=e.target.value;app.querySelector('[data-action=custom-review]').disabled=!draft.custom.trim();}});
app.addEventListener('keydown',e=>{if(e.target.hasAttribute('data-region')&&e.target.tagName.toLowerCase()!=='button'&&['Enter',' '].includes(e.key)){e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}));}});
app.addEventListener('click',e=>{
 const b=e.target.closest('button,[data-region]');if(!b)return;
 const d=b.dataset;
 // Text choices move on at once; the body map waits for "Tiếp tục" because small areas are easy to mis-tap.
 // Bản Demo chỉ có một số vùng: chạm vùng không có trong danh mục thì báo, không chọn.
 if(d.region){if(!region(d.region)){message('Bản Demo chỉ có vùng Đầu và Bụng.');return;}tap(d.region,d.part);render();return;}
 if(d.pick){setPart(d.pick);render();return;}
 if(d.name){setRegion(d.name);showRegion(draft);if(placed(draft))afterRegion();else navigate('region');return;}
 if(d.symptom){if(draft.symptom!==d.symptom)draft={region:draft.region,part:draft.part,symptom:d.symptom};navigate('details');return;}
 if(d.toggle){const [key,i]=d.toggle.split(':'),n=Number(i),list=key==='kinds'&&symptom(draft).ask.one?(draft[key]||[]).filter(x=>x===n):draft[key]||[];const on=!list.includes(n),signs=on?signsOf(draft,key,n):[];shown=signs.length?signs:null;draft={...draft,[key]:(on?[...list,n]:list.filter(x=>x!==n)).sort((a,b)=>a-b)};render();return;}
 if(d.change){change={page:d.change,draft:{...draft}};showRegion(draft);navigate(d.change);return;}
 if(d.edit){editing=Number(d.edit);draft={...items[editing]};navigate('review');return;}
 if(d.delete){const n=Number(d.delete);deleted={n,item:items[n]};items.splice(n,1);render();return;}
 switch(d.action){
  case 'back':return goBack();
  case 'begin':return begin();
  case 'end':return end();
  case 'finish':return finish();
  case 'front':case 'back-view':view=d.action==='front'?'front':'back';return render();
  case 'unzoom':zoom='';return render();
  case 'region':showRegion(draft);return navigate('region');
  case 'after-region':return afterRegion();
  case 'custom':draft={region:draft.region,part:draft.part,custom:draft.custom||''};return navigate('custom');
  case 'custom-review':draft.custom=(draft.custom||'').trim();if(draft.custom)navigate('review');return;
  case 'help-review':draft={region:draft.region,part:draft.part,help:true};return navigate('review');
  case 'save':keep();return navigate('list');
  case 'save-more':keep();return begin();
  case 'save-send':if(sending)return;keep();return sendDoctor();
  case 'more':items=[];sentList='[]';return begin();
  case 'undo':items.splice(deleted.n,0,deleted.item);listPage=Math.floor(deleted.n/pageSize());deleted=null;return render();
  case 'list-next':case 'list-prev':listPage+=d.action==='list-next'?1:-1;return render();
  case 'present':listPage=0;checkVoice();return navigate('present');
  case 'speak':return speak();
  case 'send-doctor':return sendDoctor();
  case 'stop':stopSpeech(true);return render();
  default:if(screens[d.action])navigate(d.action);
 }
});
document.querySelector('#end').onclick=finish;
document.querySelector('#end').textContent=END_LABEL;
document.querySelector('#brand').onclick=e=>{e.preventDefault();if(page!=='home')confirmEnd(true);};
window.addEventListener('popstate',()=>goBack());
window.addEventListener('resize',()=>{if(['list','present','review','sent'].includes(page))render();});
window.addEventListener('pagehide',()=>{stopSpeech();items=[];draft={};});
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload();});
try{catalog=await fetch('/web/symptom_catalog.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error();return r.json();});begin();checkVoice();}catch{app.innerHTML='<h1>Chưa tải được danh mục</h1><p>Kiểm tra kết nối tới máy chủ rồi tải lại trang.</p>';}
