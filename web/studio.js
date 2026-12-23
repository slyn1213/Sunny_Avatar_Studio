'use strict';
const $=id=>document.getElementById(id);
const paths={
 edit:'M14 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7M19 2l3 3-11 11-4 1 1-4Z',
 grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 tune:'M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
 down:'M6 9l6 6 6-6',plus:'M5 12h14M12 5v14',new:'M5 3H15l4 4v14H5zM9 14h6m-3-3v6M14 3v5h5',
 save:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',play:'M7 4v16l13-8Z',pause:'M7 5h3v14H7ZM15 5h3v14h-3Z',
 full:'M3 9V4h5M16 4h5v5M21 15v5h-5M8 20H3v-5',upload:'M12 16V3m-5 5 5-5 5 5M4 16v5h16v-5',
 ear:'M3 15V12a9 9 0 0 1 18 0v3M3 14h4v7H5a2 2 0 0 1-2-2ZM21 14h-4v7h2a2 2 0 0 0 2-2Z',
 wave:'M3 10v4M7 6v12M12 3v18M17 7v10M21 10v4',camera:'M3 5h12v14H3zM15 10l6-4v12l-6-4Z',x:'M5 5l14 14M5 19 19 5'
};
function icon(key){
 const el=document.createElement('i');
 el.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="'+(['play','pause'].includes(key)?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[key]+'"/></svg>';
 return el;
}
document.querySelectorAll('[data-icon]').forEach(e=>e.replaceWith(icon(e.dataset.icon)));
const video=$('video'), audio=$('audio'), sample=$('sample'), script=$('script'), modal=$('modal');
const media=(id,file)=>'/media/'+id+'/'+file;
const sceneNames={studio:'工作室',portrait:'竖屏全景',original:'半身近景'};
let state={people:[],jobs:[]},person,scene,voice,film,chosenJob,busy=false,bars=[],ctx,auto=false;
let viewVersion=0,mediaAction;
const voiceReady=j=>!!j&&j.voiceReady!==false;
const voiceCurrent=j=>voiceReady(j)&&j.voiceCurrent!==false;
const savedFilm=()=>voice?.films?.[scene];
const damagedFilm=()=>!!savedFilm()&&!film;
const thumb=(p,s)=>media(p.id,s==='studio'?'studio':'poster');
function picture(p,s,cls=''){
 const img=new Image();img.alt='';img.src=thumb(p,s);img.className=cls;return img;
}
function message(m='',error=false){
 for(const id of ['message','welcomeStatus']){
  $(id).textContent=m;$(id).classList.toggle('error',error);
 }
}
const fail=e=>message(e.message||String(e),true);
async function api(path,body,headers={}){
 const r=await fetch('/api/'+path,body?{method:'POST',headers:{'X-Studio':'local',...headers},body:body instanceof File?body:JSON.stringify(body)}:{});
 const j=await r.json();if(!r.ok)throw Error(j.message||'连接失败');return j;
}
function stop(){[audio,video,sample].forEach(a=>a.pause())}
const sameView=view=>view.version===viewVersion&&!busy&&!modal.open;
const mediaName=kind=>kind==='video'?'视频':'配音';
async function refreshMedia(view,kind){
 let latest;
 try{latest=await api('state')}
 catch{
  if(sameView(view))fail('暂时无法核对素材，请重试。');
  return false;
 }
 if(!sameView(view))return false;
 const job=latest.jobs.find(j=>j.id===view.job.id);
 const record=job?.films?.[view.scene];
 const voiceChanged=!job||job.hash!==view.job.hash||voiceReady(job)!==voiceReady(view.job);
 const filmChanged=record?.id!==view.record?.id||record?.hash!==view.record?.hash||record?.ready!==view.record?.ready;
 state=latest;
 if(voiceChanged||filmChanged||voiceCurrent(job)!==voiceCurrent(view.job)){
  chosenJob=job?.id;update();
 }
 if(!job){fail('这条作品已找不到，请重新选择。');return false}
 if(kind!=='video'&&voiceChanged){
  if(voiceReady(job))fail('配音已更新，请再点一次。');
  return false;
 }
 if(kind!=='voice'&&filmChanged){
  if(!damagedFilm())fail('视频已更新，请再点一次。');
  return false;
 }
 return true;
}
async function useMedia(kind,action){
 if(!voice||busy||modal.open||mediaAction===viewVersion)return;
 const view={version:viewVersion,job:voice,record:savedFilm(),scene};
 mediaAction=view.version;
 try{
  if(await refreshMedia(view,kind)&&sameView(view))await action(view);
 }catch{
  if(sameView(view)&&await refreshMedia(view,kind)&&sameView(view)){
   fail(mediaName(kind)+'暂时无法使用，请重试。');
  }
 }finally{
  if(mediaAction===view.version)mediaAction=undefined;
 }
}
function playbackFailed(kind){
 return useMedia(kind,()=>fail(mediaName(kind)+'暂时无法播放，请重试。'));
}
function toggle(a,kind){
 if(!a.paused)return a.pause();
 return useMedia(kind,async()=>{stop();await a.play()});
}
function downloadMedia(kind){
 return useMedia(kind,async view=>{
  const id=kind==='video'?view.record.id:view.job.id;
  const response=await fetch(media(id,kind));
  if(!response.ok)throw Error();
  const blob=await response.blob();
  if(!sameView(view))return;
  const url=URL.createObjectURL(blob);
  const a=document.createElement('a');
  a.href=url;a.download='Sunny-'+id+(kind==='video'?'.mp4':'.wav');
  try{a.click()}finally{setTimeout(()=>URL.revokeObjectURL(url),1000)}
 });
}
function stamp(t){return '00:'+String(Math.floor(t||0)).padStart(2,'0')}
function scrub(){
 const t=video.currentTime/(video.duration||1);
 $('time').textContent=stamp(video.currentTime);$('scrub').value=1000*t;
 $('scrub').style.setProperty('--at',t*100+'%');
}
video.ontimeupdate=video.onloadedmetadata=scrub;
$('scrub').oninput=e=>{if(video.duration)video.currentTime=video.duration*e.target.value/1000};
$('play').onclick=video.onclick=()=>{if(film)return toggle(video,'video')};
$('listen').onclick=()=>{if(voiceReady(voice))return toggle(audio,'voice')};
$('download').onclick=e=>{e.preventDefault();if(film)return downloadMedia('video')};
video.onerror=()=>{if(film&&video.error)return playbackFailed('video')};
audio.onerror=()=>{if(voiceReady(voice)&&audio.error)return playbackFailed('voice')};
for(const [a,id] of [[video,'play'],[audio,'listen']]){
 a.onplay=a.onpause=()=>{
  $(id).replaceChildren(icon(a.paused?'play':'pause'));
  $(id).ariaLabel=(a.paused?'播放':'暂停')+(id==='play'?'视频':'配音');
 };
}
$('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('screen').requestFullscreen?.()||video.webkitEnterFullscreen?.();
function draw(){
 const c=$('wave'),g=c.getContext('2d');g.clearRect(0,0,c.width,c.height);
 const f=audio.currentTime/(audio.duration||1);
 for(let i=0;i<90;i++){
  const h=bars[i]||4;g.fillStyle=i<90*f?'#0071e3':bars.length?'#729fea':'#b7bcc5';
  g.fillRect(i*10,64-h/2,5,h);
 }
}
audio.ontimeupdate=draw;
$('wave').onclick=e=>{if(audio.duration)audio.currentTime=audio.duration*e.offsetX/e.target.clientWidth};
async function waveform(v){
 ctx??=new AudioContext();
 const response=await fetch(media(v.id,'voice'));
 if(!response.ok)throw Error();
 const b=await ctx.decodeAudioData(await response.arrayBuffer());
 if(voice?.id!==v.id||voice.hash!==v.hash||!voiceReady(voice))return;
 const a=b.getChannelData(0), n=Math.max(1,Math.floor(a.length/90));
 bars=Array.from({length:90},(_,i)=>{
  let mx=0;for(let j=i*n;j<(i+1)*n;j++)mx=Math.max(mx,Math.abs(a[j]));
  return 5+118*Math.sqrt(mx);
 });draw();
}
function popup(id,name){
 viewVersion++;
 stop();$('title').textContent=name;
 for(const k of ['select','setup','create','transcribe'])$(k).hidden=k!==id;
 modal.showModal();
}
modal.onclose=()=>{
 sample.pause();
 if(clipURL){
  clip.pause();clip.onerror=clip.onloadedmetadata=null;
  clip.removeAttribute('src');clip.load();
  URL.revokeObjectURL(clipURL);clipURL=null;
  $('create').reset();
 }
};
function check(){
 const ok=Object.values(state.checks).every(Boolean);
 $('sys').textContent=ok?'设置':'待配置';$('settings').classList.toggle('warn',!ok);
 $('checks').replaceChildren();
 const counts=Object.values(state.checks);
 $('count').textContent=counts.filter(Boolean).length+' / '+counts.length;
 $('components').open=!ok;
 for(const [name,yes] of Object.entries(state.checks)){
  const r=document.createElement('p');r.className='row';
  const t=document.createElement('span');t.textContent=yes?'已找到':'缺失';t.classList.toggle('missing',!yes);r.append(name,t);$('checks').append(r);
 }
 const timing=document.createElement('p');timing.className='row';
 const mode=document.createElement('span');
 mode.textContent=({'fa-zh':'纯中文逐字对齐',missing:'请检查对齐文件'})[state.timing]||'按声音判断';
 mode.classList.toggle('missing',state.timing==='missing');
 timing.append('口型',mode);$('checks').append(timing);
 if(!ok){
  if(state.voiceIssue){
   const issue=document.createElement('p');issue.className='missing';
   issue.textContent=state.voiceIssue;issue.style.overflowWrap='anywhere';$('checks').append(issue);
  }
  const hint=document.createElement('p');hint.textContent='配置完成后，重新启动工作台。';$('checks').append(hint);
 }
}
const clientButtons=[...document.querySelectorAll('#clients button')];
const copyButton=$('copyPrompt'),promptText=$('promptText'),transfer=$('transfer');
let handingOff=false;
function available(ready){
 for(const b of [...clientButtons,copyButton,$('inspectPrompt')])b.disabled=!ready;
}
function preview(show){
 promptText.hidden=!show;
 $('inspectPrompt').textContent=show?'收起提示词':'查看提示词';
 $('inspectPrompt').setAttribute('aria-expanded',String(show));
}
$('inspectPrompt').onclick=()=>preview(promptText.hidden);
$('settings').onclick=async()=>{
 popup('setup','设置');
 if(!storage||handingOff)return;
 transfer.textContent='';preview(false);
 if(promptText.value)return;
 available(false);
 try{
  const res=await api('setup/prompt');
  if(!res.prompt)throw Error();
  promptText.value=res.prompt;available(true);
 }catch{transfer.textContent='无法读取安装提示词，请重新打开设置。'}
};
async function copyInstall(){
 try{
  await navigator.clipboard.writeText(promptText.value);
  return true;
 }catch{
  const hidden=promptText.hidden;preview(true);
  promptText.focus();promptText.select();
  try{
   if(document.execCommand('copy')){preview(!hidden);return true}
  }catch{}
  return false;
 }
}
async function handoff(button){
 if(handingOff||!promptText.value)return;
 handingOff=true;available(false);
 const target=button.dataset.client;
 const name=button.lastChild.textContent.trim();
 transfer.textContent='正在复制…';
 try{
  if(!await copyInstall()){
   transfer.textContent='剪贴板不可用。请按 Ctrl+C 复制选中的提示词。';
   return;
  }
  if(!target){transfer.textContent='已复制安装提示词。';return}
  transfer.textContent='已复制，正在打开 '+name+'…';
  const r=await api('setup/open',{target},{'Content-Type':'application/json'});
  const labels={
   unavailable:'未找到 '+name+' 的打开方式。提示词已复制，可手动粘贴。',
   failed:'未能打开 '+name+'。提示词已复制，可手动粘贴。',
   open_requested:'已复制。请在 '+name+' 的新对话中按 Ctrl+V。',
   draft_requested:'已复制并请求填入 '+name+'。若输入框为空，请按 Ctrl+V。'
  };
  transfer.textContent=labels[r.result]||'提示词已复制，请在新对话中按 Ctrl+V。';
 }catch{transfer.textContent='已复制。未能确认应用是否打开，请在新对话中按 Ctrl+V。'}
 finally{available(true);handingOff=false}
}
for(const b of [...clientButtons,copyButton])b.onclick=()=>handoff(b);
$('reference').onclick=()=>{
 sample.src=media(person.id,'reference');$('words').parentNode.hidden=$('confirm').hidden=true;
 popup('transcribe','人物原声');
};
const redoVoice=document.createElement('button');
redoVoice.className='plain';redoVoice.textContent='重新配音';redoVoice.hidden=true;
redoVoice.onclick=()=>produce(false);
$('reference').before(redoVoice);
function buttons(){
 for(const id of ['person','add','first','fresh','new','clear','import','library'])$(id).disabled=busy;
 script.readOnly=busy;
 const ready=voiceReady(voice),current=voiceCurrent(voice);
 const canUpdate=!!savedFilm()&&ready;
 const repair=damagedFilm()&&canUpdate;
 $('listen').disabled=!ready;$('reference').disabled=!person;
 $('updateLip').hidden=!canUpdate;
 $('updateLip').disabled=busy||!canUpdate;
 redoVoice.hidden=!ready||current;redoVoice.disabled=busy;
 $('speak').disabled=$('render').disabled=busy||!person||!script.value.trim();
 if(repair)$('render').disabled=true;
 if(current&&!savedFilm()&&(voice.seconds<1||voice.seconds>(scene==='studio'?11.04:14.72))){
  $('render').disabled=true;
  if(!busy)message(voice.seconds<1?'请补充口播稿，配音至少需要一秒。':'配音超过镜头时长，请缩短稿件或换镜头。',true);
 }
 $('speak').replaceChildren(icon(ready?'save':'wave'),ready?'导出配音':voice?'重新配音':'生成配音');
 $('render').replaceChildren(icon(film?'play':'camera'),film?'播放视频':repair?'视频需修复':'生成视频');
 $('counter').textContent=script.value.length+' / 120'+(!film?'　·　单段最长 '+(scene==='studio'?'11.04':'14.72')+' 秒':'');
 $('scenes').querySelectorAll('button').forEach(b=>b.disabled=busy);
}
function update(){
 if(!busy)message();
 const matches=state.jobs.filter(x=>x.person===person?.id&&x.script===script.value.trim());
 const chosen=matches.find(x=>x.id===chosenJob);
 if(!chosen)chosenJob=undefined;
 const v=chosen||matches.find(voiceCurrent)||matches[0];
 if(v?.id!==voice?.id||v?.hash!==voice?.hash||voiceReady(v)!==voiceReady(voice)){
  audio.pause();audio.removeAttribute('src');bars=[];voice=v;
  if(voiceReady(v)){
   audio.src=media(v.id,'voice');
   waveform(v).catch(()=>{if(voice?.id===v.id&&voice.hash===v.hash&&voiceReady(voice))playbackFailed('voice')});
  }
  audio.load();
 }
 voice=v;
 $('seconds').textContent=voiceReady(v)?v.seconds.toFixed(2)+' s':'—';draw();
 $('listen').title=voiceReady(v)?'播放配音':'先生成配音';
 const record=savedFilm();
 const nextFilm=record?.ready===true?record:undefined;
 const videoChanged=nextFilm?.id!==film?.id||nextFilm?.hash!==film?.hash;
 film=nextFilm;
 if(!busy){
  if(damagedFilm()){
   message(voiceReady(v)?'这段视频已丢失或损坏。点击「更新口型」，可用原配音重建当前镜头。':'这段视频不可用，原配音也已变更或缺失，请重新配音。',true);
  }else if(v&&!voiceReady(v))message('原配音已变更或缺失，请重新配音。',true);
 }
 if(videoChanged){video.pause();video.removeAttribute('src')}
 $('welcome').hidden=!!person||!$('works').hidden;$('desk').hidden=!person||!$('works').hidden;$('hud').hidden=$('download').hidden=$('format').hidden=!film;
 $('add').title='新建人物';$('fresh').title='新建口播';
 $('screen').classList.toggle('vertical',scene==='portrait');
 if(film||!person)video.removeAttribute('poster');
 else video.poster=thumb(person,scene);
 if(film){
  $('download').href=media(film.id,'video');$('download').download='Sunny-'+film.id+'.mp4';
  if(videoChanged)video.src=$('download').href;
  const mode=({'fa-zh':'逐字对齐',audio:'按声音判断',insufficient:'闭唇素材不足'})[film.alignment];
  $('format').textContent=[film.width+' × '+film.height,mode].filter(Boolean).join(' · ');
  $('length').textContent=stamp(v.seconds)+'.'+v.seconds.toFixed(2).slice(-2);
 }else{
  $('download').removeAttribute('href');$('download').removeAttribute('download');
  $('format').textContent=$('length').textContent='';
 }
 if(videoChanged)video.load();
 scrub();buttons();
}
function choose(s){
 viewVersion++;
 scene=s;$('scenes').replaceChildren();
 if(person)for(const key of person.studio?['studio','original']:person.id==='host'?['original']:['portrait','original']){
  const b=document.createElement('button');b.append(picture(person,key),sceneNames[key]);
  if(key==='portrait')b.firstChild.style.objectFit='contain';
  b.classList.toggle('on',key===scene);b.setAttribute('aria-pressed',String(key===scene));
  b.onclick=()=>{choose(key);save()};$('scenes').append(b);
 }
 update();
}
let storage;
function save(){if(person&&storage)localStorage.setItem(storage,JSON.stringify({id:person.id,text:script.value,scene,job:chosenJob}))}
function select(p,text,s,id){
 chosenJob=id;
 person=p;$('pname').textContent=p?.name||'选择人物';$('avatar').hidden=!p;
 if(p)$('avatar').src=thumb(p,'original');
 script.value=text??'';
 choose(s==='original'||!p?'original':p.studio?'studio':p.id==='host'?'original':'portrait');
}
$('person').onclick=()=>{
 if(!state.people.length)return $('add').click();
 $('select').replaceChildren();
 for(const p of state.people){
  const b=document.createElement('button');b.append(picture(p,'original','face'),p.name);
  b.onclick=()=>{modal.close();select(p,script.value);save()};$('select').append(b);
 }
 popup('select','选择人物');
};
let clipURL;
const picker=$('pick'),clip=$('clip'),hint=$('clipHelp');
const help=hint.textContent;
function inspect(file){
 if(!file||busy)return;
 if(!/\.(mp4|mov)$/i.test(file.name)||file.size>2*1024**3){
  if(modal.open)modal.close();
  return fail('请选择不超过 2 GB 的 MP4 或 MOV 视频。');
 }
 message();
 if(clipURL)URL.revokeObjectURL(clipURL);
 const transfer=new DataTransfer();transfer.items.add(file);picker.files=transfer.files;
 $('filename').textContent=file.name;$('details').textContent='读取中…';
 $('train').disabled=true;clip.hidden=false;
 hint.textContent=help;hint.classList.remove('error');
 clip.onloadedmetadata=()=>{
  const {videoWidth:w,videoHeight:h,duration:t}=clip;
  $('details').textContent=w+' × '+h+' · '+t.toFixed(1)+' 秒';
  const issue=!w||!h||Math.abs(w/h-9/16)>.002?'请先把录像裁成 9:16 竖屏。':t<44.98?'请选择至少 45 秒的录像。':'';
  hint.textContent=issue||help;hint.classList.toggle('error',!!issue);$('train').disabled=!!issue;
  if(!issue){clip.currentTime=10;$('create').elements.offset.max=Math.min(82,Math.floor(t-4))}
 };
 clip.onerror=()=>{
  clip.hidden=true;$('details').textContent='浏览器无法预览，将在导入时检查。';$('train').disabled=false;
 };
 clip.src=clipURL=URL.createObjectURL(file);
 if(!modal.open)popup('create','添加人物');
 $('create').elements.name.focus();
}
function pick(){
 if(!modal.open){$('create').reset();$('create').elements.offset.max=82}
 picker.click();
}
$('first').onclick=$('add').onclick=$('replace').onclick=pick;
picker.onchange=()=>inspect(picker.files[0]);
for(const type of ['dragenter','dragover','dragleave','drop']){
 window.addEventListener(type,e=>{
  if(!e.dataTransfer.types.includes('Files'))return;
  e.preventDefault();
  if(busy||modal.open||!$('works').hidden||!storage)return;
  document.body.classList.toggle('dragging',['dragover','dragenter'].includes(type));
  if(type==='drop'){$('create').reset();inspect(e.dataTransfer.files[0])}
 });
}

script.oninput=()=>{viewVersion++;update();save()};
$('clear').onclick=()=>{script.value='';script.oninput();script.focus()};
$('fresh').onclick=$('new').onclick=()=>{page(false);if(person)$('clear').click();else $('first').click()};
$('import').onclick=()=>$('txt').click();
$('txt').onchange=async e=>{
 const f=e.target.files[0];if(!f)return;e.target.value='';
 const t=f.size>10000?'':(await f.text()).trim();
 if(!t||t.length>120)return fail('请选择 1 至 120 字的 UTF-8 文本。');
 script.value=t;script.oninput();
};
function page(library){
 viewVersion++;
 stop();$('works').hidden=!library;$('desk').hidden=library||!person;$('welcome').hidden=library||!!person;
 $(library?'edit':'library').removeAttribute('aria-current');$(library?'library':'edit').setAttribute('aria-current','page');
 if(!library)return;
 const items=$('items');items.replaceChildren();
 for(const j of state.jobs){
  const p=state.people.find(x=>x.id===j.person);if(!p)continue;
  for(const s of Object.keys(j.films).length?Object.keys(j.films):['']){
   const b=document.createElement('button'),t=document.createElement('p'),d=document.createElement('small');
   t.textContent=j.script;d.textContent=[p.name,sceneNames[s]||'配音',j.seconds.toFixed(2)+' s',j.id.slice(4,8).replace(/(..)(..)/,'$1/$2'),s&&j.films[s].ready!==true?'视频待修复':''].filter(Boolean).join(' · ');
   b.append(picture(p,s),t,d);b.onclick=()=>{page(false);select(p,j.script,s||undefined,j.id);save()};items.append(b);
  }
 }
 items.classList.toggle('blank',!items.children.length);
 if(!items.children.length){
  const msg=document.createElement('h2');msg.textContent='还没有作品';
  const action=document.createElement('button');action.className='primary';action.textContent=person?'新建口播':'选择视频';action.onclick=()=>$('new').click();
  items.append(msg,action);
 }
 $('new').hidden=!items.children.length||items.classList.contains('blank');
}
$('library').onclick=()=>page(true);$('edit').onclick=()=>page(false);
async function run(kind,params,headers,resume){
 if(busy)return false;
 stop();busy=true;buttons();message('准备素材…');
 try{
  const task=resume||await api(kind,params,headers);
  for(;;){
   state=await api('state');const a=state.task;
   if(a.id!==task.id)throw Error('任务状态已改变，请刷新。');
   if(a.state==='error')throw Error(a.message);
   if(a.state==='done'){
    if(kind==='train'){select(state.people.find(x=>x.id===a.result),script.value);$('create').reset()}
    else{
     const job=state.jobs.find(x=>x.id===a.result);
     select(state.people.find(x=>x.id===job.person),job.script,scene,job.id);
    }
    save();message();break;
   }
   message((a.step||'准备素材')+'…');await new Promise(r=>setTimeout(r,1100));
  }
 }catch(e){update();fail(e);return false}
 finally{busy=false;buttons()}
 return true;
}
$('create').onsubmit=async e=>{
 e.preventDefault();
 if(busy||$('train').disabled)return;
 const f=new FormData(e.target);modal.close();
 await run('train',f.get('file'),{'X-Name':encodeURIComponent(f.get('name')),'X-Start':f.get('offset')});
};
async function produce(render,reference){
 if(busy||!person||!script.value.trim())return;
 const current=voiceCurrent(voice);
 if(!current&&!person.hasText&&!reference){
  auto=render;sample.src=media(person.id,'reference');$('words').value='';
  $('words').parentNode.hidden=$('confirm').hidden=false;popup('transcribe','核对人物原声');return;
 }
 if(!current&&!await run('voice',{person:person.id,script:script.value,reference}))return;
 if(render&&voiceCurrent(voice)&&!film)await run('render',{voice:voice.id,scene});
}
$('confirm').onclick=()=>{
 const t=$('words').value.trim();if(!t){$('words').focus();return}
 modal.close();produce(auto,t);
};
$('speak').onclick=()=>{
 if(busy)return;
 if(!voiceReady(voice))return produce(false);
 return downloadMedia('voice');
};
$('render').onclick=()=>{if(film)return toggle(video,'video');if(!damagedFilm()||!voiceReady(voice))return produce(true)};
$('updateLip').onclick=()=>{
 if(!savedFilm()||!voiceReady(voice))return;
 return useMedia('update',async view=>{
  if(await run('render',{voice:view.job.id,scene:view.scene,frozen:true})){
   if(!film)return update();
   message(film.id===view.record.id?'设置和素材未变，已核对原视频。':'已按当前设置更新口型。');
  }
 });
};
async function boot(){
 if(location.pathname.endsWith('index.html')){
  select(null,'');$('sys').textContent='离线';
  $('setup').textContent='请双击 Start.cmd 启动工作台。';
  $('first').onclick=$('add').onclick=$('person').onclick=()=>$('settings').click();
  return;
 }
 state=await api('state');check();
 storage='studio.draft.'+state.workspace;
 if(!state.people.length)select(null,'');
 const j=state.jobs[0];let d;
 try{d=JSON.parse(localStorage.getItem(storage)||'null')}catch{}
 if(!state.people.some(x=>x.id===d?.id))d=null;
 const p=state.people.find(x=>x.id===(d?.id||j?.person))||state.people[0];
 if(p)select(p,d?.text??j?.script,d?.scene||Object.keys(j?.films||{})[0],d?.job);
 if(state.task.state==='running')await run(state.task.kind,null,null,state.task);
}
boot().catch(e=>{select(null,'');fail('连接失败，请重新启动工作台。')});
