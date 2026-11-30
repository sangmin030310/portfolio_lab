'use strict';
const $=id=>document.getElementById(id);
const clone=x=>JSON.parse(JSON.stringify(x));
const split=s=>s.split(',').map(x=>x.trim()).filter(Boolean);
const today=()=>new Date().toLocaleDateString('sv-SE');
const site='https://sangmin030310.github.io/portfolio_lab/';
function initialTarget(){const q=new URLSearchParams(location.search);return {entry:q.get('entry'),profile:q.get('profile')==='1',newType:q.get('new')}}
function rememberTarget(){const q=new URLSearchParams();if(isProfile)q.set('profile','1');else if(data.entries.some(e=>e.id===selected))q.set('entry',selected);else q.set('new',$('type').value);sessionStorage.setItem('portfolio-ai-return',q.toString())}
let data=null,base='',revision='',publicData=null,selected=null,isProfile=false,proposal=null,proposalSource='',history=[],chatLoading=false,chatGeneration=0,threadId='',threads=[],mode='work',attachments=[],attachmentBusy=false,dirty=false,timer=null,saving=false,busy=false,conflict=false,ready=false;
const entryKeys=['type','date','title','subtitle','body','tags','status','cover','link','video'];
const pkeys={name:'pName',role:'pRole',school:'pSchool',headline:'pHeadline',intro:'pIntro',skills:'pSkills',github:'pGithub',email:'pEmail'};
const say=t=>$('message').textContent=t;
async function api(path,body){
 const response=await fetch('/api/'+path,{method:body===undefined?'GET':'POST',headers:body===undefined?{}:{'Content-Type':'application/json','X-Portfolio-Request':'1'},body:body===undefined?undefined:JSON.stringify(body),cache:'no-store'});
 let result;try{result=await response.json()}catch{throw Error('서버 응답 오류')}
 if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'요청 실패 ('+response.status+')');return result;
}
function formValue(){
 if(isProfile)return Object.fromEntries(Object.entries(pkeys).map(([k,id])=>[k,k==='skills'?split($(id).value):$(id).value]));
 return {id:selected,type:$('type').value,theme:data?.entries.find(e=>e.id===selected)?.theme||'blue',...Object.fromEntries(entryKeys.map(k=>[k,k==='tags'?split($(k).value):$(k).value]))};
}
function validForm(v){return isProfile?v.name.trim()&&v.headline.trim():v.title.trim()&&v.body.trim()}
function stage(){const v=formValue();if(!validForm(v))return false;if(isProfile)data.profile=v;else{let i=data.entries.findIndex(e=>e.id===selected);if(i<0)data.entries.push(v);else data.entries[i]=v}return true}
function clearProposal(){proposal=null;$('proposal').hidden=true}
function refreshPreview(){
 const v=formValue();$('preview').innerHTML='<h2>'+esc(isProfile?v.headline:v.title)+'</h2>'+markdown(isProfile?v.intro:v.body);
 if(!isProfile&&v.cover&&safeUrl(v.cover,true)){$('preview').insertAdjacentHTML('afterbegin','<img alt="대표 이미지" src="'+esc(safeUrl(v.cover,true))+'">')}
}
function renderList(){
 const q=$('search').value.toLowerCase();$('list').replaceChildren();
 for(const e of data.entries.filter(e=>(e.title+' '+e.tags.join(' ')).toLowerCase().includes(q))){const b=document.createElement('button');b.type='button';b.textContent=e.title+' · '+types[e.type];b.className=e.id===selected&&!isProfile?'selected':'';b.onclick=()=>switchTo(e.id);$('list').append(b)}
}
function show(id=null,profile=false){
 clearTimeout(timer);clearProposal();
 isProfile=profile;selected=id||('entry-'+crypto.randomUUID().replaceAll('-',''));
 $('entryForm').hidden=profile;$('profileForm').hidden=!profile;
 $('editHeading').textContent=profile?'프로필 편집':id?'기록 편집':'새 기록';
 if(profile)for(const [k,v] of Object.entries(pkeys))$(v).value=k==='skills'?data.profile.skills.join(', '):data.profile[k]||'';
 else {const e=data.entries.find(e=>e.id===id)||{type:'post',date:today(),tags:[]};for(const k of entryKeys)$(k).value=k==='tags'?(e.tags||[]).join(', '):e[k]||'';$('image').value='';$('delete').disabled=!id}
 const view=$('viewEntry');view.href=site+(profile?'#about':id?'#entry/'+encodeURIComponent(id):'#post');view.hidden=!profile&&!id;
 dirty=false;renderList();refreshPreview();renderPublished();showEditorTab('draft');updateContext();
}
async function saveDraft(){
 if(!ready||saving||busy||conflict||!dirty)return;
 if(!stage()){$('saveStatus').textContent='제목과 본문을 입력하세요 · 아직 저장되지 않음';return}
 const snapshot=JSON.stringify(data);saving=true;let savedOK=false;
 try{const d=await api('draft',{data:clone(data),base,revision});revision=d.revision;savedOK=true;dirty=JSON.stringify(data)!==snapshot||JSON.stringify(formValue())!==JSON.stringify(isProfile?data.profile:data.entries.find(e=>e.id===selected));$('saveStatus').textContent=dirty?'편집 중':'초안 저장 완료';renderList()}
 catch(e){$('saveStatus').textContent='저장 실패';say(e.message);if(e.message.includes('다른 탭'))conflict=true}
 finally{saving=false;if(savedOK&&dirty&&!conflict){clearTimeout(timer);timer=setTimeout(saveDraft,1200)}}
}
async function switchTo(id,profile=false){
 if(!ready||saving||busy||chatLoading)return;
 if(dirty){await saveDraft();if(dirty&&!confirm('저장되지 않은 편집을 버리고 이동할까요?'))return}
 show(id,profile)
}
function changed(){dirty=true;clearProposal();refreshPreview();updateContext();$('saveStatus').textContent='편집 중…';clearTimeout(timer);timer=setTimeout(saveDraft,800)}
function renderPublished(){
 const p=isProfile?publicData?.profile:publicData?.entries.find(e=>e.id===selected);
 const pane=$('publishedPreview');pane.replaceChildren();
 if(!p){$('publishedStatus').textContent='아직 GitHub에 공개되지 않은 새 기록입니다.';return}
 $('publishedStatus').textContent='GitHub에서 읽어온 공개 원본 · 초안은 포함되지 않습니다.';
 const heading=document.createElement('h2');heading.textContent=isProfile?p.headline:p.title;pane.append(heading);
 const sub=document.createElement('p');sub.className='sub';sub.textContent=isProfile?(p.role||''):[p.date,p.status,p.subtitle].filter(Boolean).join(' · ');pane.append(sub);
 const image=!isProfile?safeUrl(p.cover,true):null;
 if(image){const img=document.createElement('img');img.src=image;img.alt='공개 대표 이미지';pane.append(img)}
 const body=document.createElement('div');body.innerHTML=markdown(isProfile?p.intro:p.body);pane.append(body);
}
function showEditorTab(tab){
 const pub=tab==='public';$('publishedPane').hidden=!pub;$('draftPane').hidden=pub;
 for(const [id,on] of [['draftTab',!pub],['publicTab',pub]]){$(id).classList.toggle('primary',on);$(id).setAttribute('aria-pressed',String(on))}
 if(pub)renderPublished()
}
$('draftTab').onclick=()=>showEditorTab('draft');$('publicTab').onclick=()=>showEditorTab('public');
function updateContext(){
 $('chatContext').textContent=(mode==='work'?'수정 대상 · ':$('includeCurrent').checked?'참고 중 · ':'글 참고 안 함 · ')+(isProfile?'프로필':$('title').value||'새 기록');
}
function setMode(value){
 if(busy||saving)return;
 mode=value==='work'?'work':'chat';
 document.querySelector('.studio-bar').hidden=false;$('contextToggle').hidden=mode==='work';
 for(const [id,v] of [['chatMode','chat'],['workMode','work']]){$(id).classList.toggle('primary',mode===v);$(id).setAttribute('aria-pressed',String(mode===v))}
 $('modeNote').textContent=mode==='chat'?'질문·검토만 합니다. 글 수정 제안은 Work에서 요청하세요.':'현재 글을 바탕으로 수정안을 만들고 게시할 수 있습니다.';
 clearProposal();updateContext();try{localStorage.setItem('portfolio-mode',mode)}catch{}
}
function chatKey(){return threadId}
function turn(role,text,images=[]){
 const el=document.createElement('div');el.className='chat-turn '+role;
 const label=document.createElement('span');label.className='speaker';label.textContent=role==='user'?'나':role==='error'?'연결 오류':'ChatGPT';
 const bubble=document.createElement('div');bubble.className='bubble';
 if(role==='assistant')bubble.innerHTML=markdown(text);else bubble.textContent=text;
 for(const ref of images){if(!/^[a-f0-9]{32}$/.test(ref))continue;const im=document.createElement('img');im.className='chat-image';im.src='/api/chat-image/'+ref;im.alt='첨부 이미지';bubble.append(im)}
 el.append(label,bubble);$('chat').append(el);$('chat').scrollTop=$('chat').scrollHeight;return el;
}
function syncSend(){const blocked=!ready||busy||chatLoading||attachmentBusy;$('ask').disabled=blocked||!$('model').value;$('newChat').disabled=blocked;$('deleteChat').disabled=blocked||!history.length;$('chatImage').disabled=blocked;$('chatMode').disabled=busy;$('workMode').disabled=busy}
function renderChat(){
 $('chat').replaceChildren();
 if(!history.length){const el=document.createElement('div');el.className='chat-empty';el.textContent='무엇을 도와드릴까요? 질문하거나 새로운 글을 함께 작성해 보세요.';$('chat').append(el)}
 else for(const h of history)turn(h.role,h.content,h.images||[]);
 $('chatSuggestions').hidden=!!history.length;
 $('chatTitle').textContent=history.find(h=>h.role==='user')?.content.slice(0,45)||'새 채팅';
 syncSend();
}
function renderThreads(){
 const q=$('chatSearch').value.trim().toLowerCase();$('chatList').replaceChildren();
 for(const t of threads.filter(t=>t.title.toLowerCase().includes(q))){
  const b=document.createElement('button');b.type='button';b.textContent=t.title;b.title=t.title;b.className=t.id===threadId?'selected':'';b.onclick=()=>openThread(t.id);$('chatList').append(b)
 }
}
async function refreshThreads(){try{threads=await api('chats');renderThreads()}catch(e){say(e.message)}}
async function openThread(id){
 if(busy||chatLoading||attachmentBusy||!ready)return;
 if(attachments.length&&!confirm('전송하지 않은 첨부 이미지를 버릴까요?'))return;
 attachments=[];renderAttachments();$('instruction').value='';clearProposal();
 threadId=id;chatLoading=true;const generation=++chatGeneration;syncSend();$('chat').textContent='대화 불러오는 중…';
 try{const items=await api('chat/'+encodeURIComponent(id));if(generation!==chatGeneration)return;history=Array.isArray(items)?items:[];sessionStorage.setItem('portfolio-thread',id)}
 catch(e){if(generation!==chatGeneration)return;history=[];say('대화 불러오기 실패: '+e.message)}
 finally{if(generation===chatGeneration){chatLoading=false;renderChat();renderThreads();syncSend()}}
}
function newThread(){return openThread('thread-'+crypto.randomUUID().replaceAll('-',''))}
async function persistChat(){await api('chat/'+encodeURIComponent(chatKey()),{turns:history});await refreshThreads()}
function addTurn(role,content,context='',images=[]){history.push({role,content:content.slice(0,16000),context:context.slice(0,16000),images});renderChat()}
$('newChat').onclick=newThread;
$('deleteChat').onclick=async()=>{if(!ready||busy||chatLoading||!confirm('현재 대화를 삭제할까요? 작성한 글은 유지됩니다.'))return;chatLoading=true;syncSend();try{await api('chat/'+encodeURIComponent(chatKey()),{turns:[]});history=[];await refreshThreads()}catch(e){say(e.message)}finally{chatLoading=false;syncSend()}await newThread()};
$('chatSearch').oninput=renderThreads;
$('chatMode').onclick=()=>setMode('chat');$('workMode').onclick=()=>setMode('work');$('includeCurrent').onchange=updateContext;
$('chatSuggestions').onclick=e=>{const prompt=e.target.closest('[data-prompt]')?.dataset.prompt;if(prompt){$('instruction').value=prompt;$('instruction').focus()}};
function renderAttachments(){
 $('attachments').replaceChildren();
 attachments.forEach((item,i)=>{const row=document.createElement('div');row.className='attachment';const im=document.createElement('img');im.src=item.preview;im.alt='첨부 미리보기';const b=document.createElement('button');b.type='button';b.className='btn';b.textContent='×';b.setAttribute('aria-label','첨부 제거');b.onclick=()=>{attachments.splice(i,1);renderAttachments()};row.append(im,b);$('attachments').append(row)});
}
async function prepareImage(file){
 if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>12*1024*1024)throw Error('12MB 이하 PNG/JPEG/WebP 이미지만 선택하세요.');
 const bitmap=await createImageBitmap(file);try{const scale=Math.min(1,1400/Math.max(bitmap.width,bitmap.height));const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);const preview=canvas.toDataURL('image/jpeg',.72);if(preview.length>1333333)throw Error('이미지가 너무 큽니다. 크기를 줄여 주세요.');return {preview}}finally{bitmap.close()}
}
$('chatImage').onchange=async()=>{if(busy)return;attachmentBusy=true;syncSend();try{for(const file of [...$('chatImage').files]){if(attachments.length>=3){say('한 번에 이미지는 3장까지 첨부할 수 있습니다.');break}attachments.push(await prepareImage(file))}renderAttachments()}catch(e){say(e.message)}finally{attachmentBusy=false;$('chatImage').value='';syncSend()}};
for(const id of ['effort','fourWalls','customPrompt']){
 const el=$(id);try{const val=localStorage.getItem('portfolio-pref-'+id);if(val!==null){if(el.type==='checkbox')el.checked=val==='true';else el.value=val}}catch{}
 el.addEventListener('change',()=>{try{localStorage.setItem('portfolio-pref-'+id,el.type==='checkbox'?String(el.checked):el.value)}catch{}})
}
function loadProposal(p){
 proposal=p;proposalSource=JSON.stringify(formValue());$('compare').replaceChildren();
 for(const [k,v] of Object.entries(p)){const before=formValue()[k];if(JSON.stringify(before)===JSON.stringify(v))continue;const box=document.createElement('div');box.className='compare-item';const h=document.createElement('strong');h.textContent=k;box.append(h);for(const [label,value] of [['수정 전',before],['수정 후',v]]){const cap=document.createElement('small');cap.textContent=label;const pre=document.createElement('pre');pre.textContent=Array.isArray(value)?value.join(', '):value||'';box.append(cap,pre)}$('compare').append(box)}
 $('proposal').hidden=false;
}
async function refreshAI(){
 const s=await api('status');$('connection').textContent=s.github?'GitHub 토큰 설정됨 · 공개본 읽기 연결 확인':'GitHub 토큰 없음';
 $('aiStatus').textContent=s.ai?'연결 계정: '+s.account:(s.account?'계정 연결됨 · 플랜 사용 권한 없음':'ChatGPT 계정을 연결하세요.');
 $('disconnect').hidden=!s.account;$('connect').hidden=s.ai;
 $('model').replaceChildren();syncSend();
 if(s.ai){try{for(const m of await api('ai/models')){const o=document.createElement('option');o.value=m.id;o.textContent=m.name;$('model').append(o)}syncSend()}catch(e){$('aiStatus').textContent=e.message}}
}
async function start(){
 try{await api('status')}catch{return}
 $('loginPanel').hidden=true;$('studio').hidden=false;$('logout').hidden=false;
 try{
  const [pub,draft]=await Promise.all([api('public'),api('draft')]);publicData=pub.data;data=draft?draft.data:clone(pub.data);base=draft?draft.base:pub.sha;revision=draft?.revision||'';conflict=false;ready=true;let target=initialTarget();if(!location.search){try{const saved=sessionStorage.getItem('portfolio-ai-return');if(saved){const q=new URLSearchParams(saved);target={entry:q.get('entry'),profile:q.get('profile')==='1',newType:q.get('new')};sessionStorage.removeItem('portfolio-ai-return')}}catch{}}if(target.profile)show(null,true);else if(Object.hasOwn(types,target.newType)){show(null);$('type').value=target.newType;refreshPreview()}else if(target.entry&&data.entries.some(e=>e.id===target.entry))show(target.entry);else{show(data.entries[0]?.id);if(target.entry)say('요청한 기록을 찾지 못했습니다. 목록에서 선택하세요.')}
  $('saveStatus').textContent=draft?'서버 초안 복구됨':'최신 공개본';
  if(base!==pub.sha)say('공개본이 다른 곳에서 변경되었습니다. 초안은 보존되며 게시 시 충돌 검사를 수행합니다.');
  try{setMode(localStorage.getItem('portfolio-mode')||'work')}catch{setMode('work')}
  await refreshThreads();let remembered='';try{remembered=sessionStorage.getItem('portfolio-thread')||''}catch{};await openThread(threads.some(t=>t.id===remembered)?remembered:threads[0]?.id||('thread-'+crypto.randomUUID().replaceAll('-','')));await refreshAI();
 }catch(e){say(e.message)}
}
$('loginForm').onsubmit=async e=>{e.preventDefault();try{await api('login',{password:$('password').value});$('password').value='';await start()}catch(e){$('loginMessage').textContent=e.message}};
$('logout').onclick=async()=>{if(dirty&&!confirm('저장되지 않은 작업이 있습니다. 로그아웃할까요?'))return;try{await api('logout',{});location.reload()}catch(e){say(e.message)}};
$('entryForm').onsubmit=$('profileForm').onsubmit=e=>{e.preventDefault();saveDraft()};
$('entryForm').addEventListener('input',changed);$('profileForm').addEventListener('input',changed);
$('new').onclick=()=>switchTo(null);$('profile').onclick=()=>switchTo(null,true);$('search').oninput=()=>data&&renderList();
$('save').onclick=()=>saveDraft();$('undo').onclick=()=>{if(!data||saving||busy)return;if(confirm('현재 화면의 미저장 편집을 되돌릴까요?'))show(isProfile?null:selected,isProfile)};
$('delete').onclick=async()=>{if(!ready||busy||saving||!confirm('이 기록을 초안에서 삭제할까요? 공개본은 게시 전까지 변경되지 않습니다.'))return;data.entries=data.entries.filter(e=>e.id!==selected);const original=dirty;dirty=false;try{const d=await api('draft',{data,base,revision});revision=d.revision;show(data.entries[0]?.id);say('초안에서 삭제했습니다.')}catch(e){dirty=original;say(e.message+' · 다시 불러오세요.')}};
$('image').onchange=async()=>{const f=$('image').files[0];if(!f)return;if(f.size>1048576||!['image/png','image/jpeg','image/webp','image/gif'].includes(f.type)){say('1MB 이하의 이미지 파일만 지원합니다.');return}const r=new FileReader();r.onload=()=>{$('cover').value=r.result;changed()};r.readAsDataURL(f)};
document.querySelector('.writing-tools').onclick=e=>{const k=e.target.closest('[data-insert]')?.dataset.insert;if(!k)return;const t=$('body'),v=t.value.slice(t.selectionStart,t.selectionEnd)||'내용',f={heading:'\n## '+v+'\n',bold:'**'+v+'**',list:'\n- '+v+'\n',code:'\n'+String.fromCharCode(96).repeat(3)+'python\n'+v+'\n'+String.fromCharCode(96).repeat(3)+'\n'};t.setRangeText(f[k],t.selectionStart,t.selectionEnd,'end');t.focus();changed()};
$('backup').onclick=()=>{if(!data)return;const copy=clone(data);const current=formValue();if(validForm(current)){if(isProfile)copy.profile=current;else{const i=copy.entries.findIndex(e=>e.id===selected);if(i<0)copy.entries.push(current);else copy.entries[i]=current}}downloadFile('portfolio-backup.json',JSON.stringify(copy,null,2))};
$('reload').onclick=async()=>{if(!ready||saving||busy)return;try{const latest=await api('public');if(!confirm('최신 공개본으로 작업을 바꿀까요? 기존 초안은 JSON 백업 후 진행하세요.'))return;const d=await api('draft',{data:latest.data,base:latest.sha,revision});data=d.data;base=d.base;revision=d.revision;publicData=clone(latest.data);conflict=false;show(data.entries[0]?.id);say('최신 공개본을 불러왔습니다.')}catch(e){say(e.message)}};
$('history').onclick=async()=>{try{$('versions').replaceChildren();for(const h of await api('history')){const box=document.createElement('div');box.className='version';const t=document.createElement('p');t.textContent=h.date.slice(0,10)+' · '+h.message;const b=document.createElement('button');b.className='btn';b.textContent='이 버전 복구';b.onclick=async()=>{if(saving||busy||!confirm('선택한 버전을 초안으로 복구할까요? 현재 초안은 먼저 백업하세요.'))return;try{const [old,latest]=await Promise.all([api('history/'+h.sha),api('public')]);const d=await api('draft',{data:old.data,base:latest.sha,revision});data=d.data;base=d.base;revision=d.revision;publicData=latest.data;show(data.entries[0]?.id);say('이전 버전을 초안으로 복구했습니다. 확인 후 게시하세요.')}catch(e){say(e.message)}};box.append(t,b);$('versions').append(box)}}catch(e){say(e.message)}};
$('publish').onclick=async()=>{if(!ready||saving||busy)return;if(dirty)await saveDraft();if(dirty||conflict){say('미저장 변경 또는 충돌을 먼저 해결하세요.');return}busy=true;$('publish').disabled=true;try{const latest=await api('public');if(latest.sha!==base)throw Error('공개 원본이 변경됐습니다. 초안을 백업하고 최신 공개본과 비교하세요.');const old=new Map(latest.data.entries.map(e=>[e.id,e])),next=new Map(data.entries.map(e=>[e.id,e]));const changed=[...next].filter(([id,e])=>JSON.stringify(old.get(id))!==JSON.stringify(e)).map(([id,e])=>(old.has(id)?'수정: ':'추가: ')+e.title);for(const [id,e] of old)if(!next.has(id))changed.push('삭제: '+e.title);if(JSON.stringify(latest.data.profile)!==JSON.stringify(data.profile))changed.push('프로필 변경');if(!changed.length){say('공개할 변경이 없습니다.');return}if(!confirm('다음 변경을 인터넷에 공개합니다. 개인정보 및 저작권을 확인했나요?\n\n'+changed.join('\n')))return;const d=await api('publish',{data,base,revision,confirm:true});base=d.sha;revision=d.revision||revision;publicData=clone(data);renderPublished();$('saveStatus').textContent='GitHub 저장 완료';say((d.warning||'GitHub 커밋 완료. Pages 배포가 끝나면 공개 사이트에 반영됩니다.')+(d.commit?' · '+d.commit.slice(0,7):''))}catch(e){say(e.message)}finally{busy=false;$('publish').disabled=false;if(dirty){clearTimeout(timer);timer=setTimeout(saveDraft,800)}}};
$('connect').onclick=async()=>{if(dirty)await saveDraft();if(dirty){say('계정을 연결하기 전에 현재 글을 저장하세요. 빈 새 글은 목록에서 다른 글을 선택한 뒤 연결하세요.');return}try{rememberTarget();const r=await api('ai/connect',{});window.location.href=r.url}catch(e){say(e.message)}};
$('disconnect').onclick=async()=>{try{const r=await api('ai/disconnect',{});await refreshAI();say(r.warning||'ChatGPT 연결을 해제했습니다.')}catch(e){say(e.message)}};
$('chatForm').onsubmit=async e=>{
 e.preventDefault();const instruction=$('instruction').value.trim()||(attachments.length?'첨부 이미지를 설명해 주세요.':'');
 if(!ready||!instruction||!$('model').value||busy||chatLoading||saving||attachmentBusy)return;
 if(history.length>198){say('한 대화의 저장 한도(200개 메시지)에 도달했습니다. 새 채팅을 시작해 주세요.');return}
 const useCurrent=mode==='work'||$('includeCurrent').checked;const current=useCurrent?formValue():{},target=selected,profile=isProfile,requestMode=mode,requestEffort=$('effort').value||'auto';
 const previous=history.slice(-8).map(h=>({role:h.role,content:(h.context||h.content).slice(0,15000),images:h.images||[]}));
 while(JSON.stringify(previous).length>45000)previous.shift();
 busy=true;syncSend();clearProposal();$('aiStatus').textContent='ChatGPT가 답변을 작성 중입니다…';
 let pending=null;const pendingFiles=[...attachments];let sent=false;
 try{
  const imageIds=[];for(const file of pendingFiles){const uploaded=await api('chat-image',{image:file.preview.split(',')[1]});imageIds.push(uploaded.id)}
  $('instruction').value='';attachments=[];renderAttachments();addTurn('user',instruction,'',imageIds);sent=true;
  await persistChat();pending=turn('assistant','답변 작성 중…');
  const r=await api('ai/rewrite',{model:$('model').value,instruction,current,history:previous,mode:requestMode,include_current:useCurrent,effort:requestEffort,four_walls:$('fourWalls').checked,custom_prompt:$('customPrompt').value,images:imageIds});
  const reply=r.reply||r.text||'응답이 비어 있습니다.';
  addTurn('assistant',reply,r.proposal?reply+'\n편집 제안: '+JSON.stringify(r.proposal):reply);
  if(requestMode==='work'&&target===selected&&profile===isProfile&&JSON.stringify(current)===JSON.stringify(formValue())&&r.proposal&&Object.keys(r.proposal).length)loadProposal(r.proposal);
  else if(r.proposal)say('답변 중 작업 대상이 변경되어 수정 제안을 적용하지 않았습니다.');
  try{await persistChat()}catch(err){say('응답은 받았으나 대화 저장 실패: '+err.message)}
 }catch(err){if(pending)pending.remove();turn('error',err.message);if(!sent){$('instruction').value=instruction;attachments=pendingFiles;renderAttachments()}else say('요청은 대화 기록에 유지됩니다. 모델 또는 옵션을 변경해 다시 질문할 수 있습니다.')}
 finally{busy=false;syncSend();$('aiStatus').textContent='ChatGPT · 대화 준비';if(dirty){clearTimeout(timer);timer=setTimeout(saveDraft,800)}$('instruction').focus()}
};
$('instruction').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){e.preventDefault();if(!$('ask').disabled)$('chatForm').requestSubmit()}});
$('model').addEventListener('change',syncSend);
$('apply').onclick=()=>{if(!proposal||proposalSource!==JSON.stringify(formValue())){clearProposal();say('편집 내용이 변경되었습니다. 다시 요청하세요.');return}for(const [k,v] of Object.entries(proposal)){const id=isProfile?pkeys[k]:k;if(id&&$(id))$(id).value=Array.isArray(v)?v.join(', '):v}clearProposal();changed();showEditorTab('draft');say('AI 수정안을 편집기에 적용했습니다. 공개 전 검토하세요.')};
$('discard').onclick=clearProposal;
window.addEventListener('beforeunload',e=>{if(dirty||saving){e.preventDefault();e.returnValue=''}});
setupTheme();start();
