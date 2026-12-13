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
let state={people:[],jobs:[]},person,scene,voice,film,busy=false,bars=[],ctx,auto=false;
const thumb=(p,s)=>media(p.id,s==='studio'?'studio':'poster');
function picture(p,s,cls=''){
 const img=new Image();img.alt='';img.src=thumb(p,s);img.className=cls;return img;
}
function message(m='',error=false){$('message').textContent=m;$('message').classList.toggle('error',error)}
const fail=e=>message(e.message||String(e),true);
async function api(path,body,headers={}){
 const r=await fetch('/api/'+path,body?{method:'POST',headers:{'X-Studio':'local',...headers},body:body instanceof File?body:JSON.stringify(body)}:{});
 const j=await r.json();if(!r.ok)throw Error(j.message||'连接失败');return j;
}
function stop(){[audio,video,sample].forEach(a=>a.pause())}
function toggle(a){
 if(!a.paused)return a.pause();
 stop();a.play().catch(fail);
}
function stamp(t){return '00:'+String(Math.floor(t||0)).padStart(2,'0')}
function scrub(){
 const t=video.currentTime/(video.duration||1);
 $('time').textContent=stamp(video.currentTime);$('scrub').value=1000*t;
 $('scrub').style.setProperty('--at',t*100+'%');
}
video.ontimeupdate=video.onloadedmetadata=scrub;
$('scrub').oninput=e=>{if(video.duration)video.currentTime=video.duration*e.target.value/1000};
$('play').onclick=video.onclick=()=>{if(film)toggle(video)};
$('listen').onclick=()=>toggle(audio);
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
  const h=bars[i]||4;g.fillStyle=i<90*f?'#b38240':bars.length?'#336953':'#bec6b8';
  g.fillRect(i*10,64-h/2,5,h);
 }
}
audio.ontimeupdate=draw;
$('wave').onclick=e=>{if(audio.duration)audio.currentTime=audio.duration*e.offsetX/e.target.clientWidth};
async function waveform(v){
 ctx??=new AudioContext();
 const b=await ctx.decodeAudioData(await (await fetch(media(v.id,'voice'))).arrayBuffer());
 if(voice!==v)return;
 const a=b.getChannelData(0), n=Math.max(1,Math.floor(a.length/90));
 bars=Array.from({length:90},(_,i)=>{
  let mx=0;for(let j=i*n;j<(i+1)*n;j++)mx=Math.max(mx,Math.abs(a[j]));
  return 5+118*Math.sqrt(mx);
 });draw();
}
function popup(id,name){
 stop();$('title').textContent=name;
 for(const k of ['select','setup','create','transcribe'])$(k).hidden=k!==id;
 modal.showModal();
}
modal.onclose=()=>sample.pause();
function check(){
 const ok=Object.values(state.checks).every(Boolean);
 $('sys').textContent=ok?'本地运行':'待配置';$('settings').classList.toggle('warn',!ok);
 $('setup').replaceChildren();
 for(const [name,yes] of Object.entries(state.checks)){
  const r=document.createElement('p');r.className='row';
  const t=document.createElement('span');t.textContent=yes?'已找到':'缺失';r.append(name,t);$('setup').append(r);
 }
 if(!ok)$('setup').append('请按 README 配置缺少的组件，然后重新启动。');
}
$('settings').onclick=()=>popup('setup','本机配置');
$('reference').onclick=()=>{
 sample.src=media(person.id,'reference');$('words').parentNode.hidden=$('confirm').hidden=true;
 popup('transcribe','人物原声');
};
function buttons(){
 for(const id of ['person','add','first','fresh','new','clear','import','library'])$(id).disabled=busy;
 script.readOnly=busy;
 $('listen').disabled=!voice;$('reference').disabled=!person;
 $('speak').disabled=$('render').disabled=busy||!person||!script.value.trim();
 if(voice&&!film&&(voice.seconds<1||voice.seconds>(scene==='studio'?11.04:14.72))){
  $('render').disabled=true;
  if(!busy)message(voice.seconds<1?'请补充口播稿，配音至少需要一秒。':'配音超过镜头时长，请缩短稿件或换镜头。',true);
 }
 $('speak').replaceChildren(icon(voice?'save':'wave'),voice?'导出配音':'生成配音');
 $('render').replaceChildren(icon(film?'play':'camera'),film?'播放视频':'生成视频');
 $('counter').textContent=script.value.length+' / 120'+(!film?'　·　单段最长 '+(scene==='studio'?'11.04':'14.72')+' 秒':'');
 $('scenes').querySelectorAll('button').forEach(b=>b.disabled=busy);
}
function update(){
 if(!busy)message();
 const v=state.jobs.find(x=>x.person===person?.id&&x.script===script.value.trim());
 if(v!==voice){
  audio.pause();audio.removeAttribute('src');bars=[];voice=v;
  if(v){audio.src=media(v.id,'voice');waveform(v).catch(fail)}
  audio.load();
 }
 $('seconds').textContent=v?v.seconds.toFixed(2)+' s':'—';draw();
 $('listen').title=v?'播放配音':'先生成配音';
 film=v?.films[scene];video.pause();video.removeAttribute('src');
 $('empty').hidden=!!person;$('hud').hidden=$('download').hidden=$('format').hidden=!film;
 $('add').title='新建人物';$('fresh').title='新建口播';
 $('screen').classList.toggle('vertical',scene==='portrait');
 if(film||!person)video.removeAttribute('poster');
 else video.poster=thumb(person,scene);
 if(film){
  video.src=$('download').href=media(film.id,'video');$('download').download='Sunny-'+film.id+'.mp4';
  $('format').textContent=film.width+' × '+film.height;
  $('length').textContent=stamp(v.seconds)+'.'+v.seconds.toFixed(2).slice(-2);
 }
 video.load();scrub();buttons();
}
function choose(s){
 scene=s;$('scenes').replaceChildren();
 if(person)for(const key of person.studio?['studio','original']:person.id==='host'?['original']:['portrait','original']){
  const b=document.createElement('button');b.append(picture(person,key),sceneNames[key]);
  if(key==='portrait')b.firstChild.style.objectFit='contain';
  b.classList.toggle('on',key===scene);b.setAttribute('aria-pressed',String(key===scene));
  b.onclick=()=>{choose(key);save()};$('scenes').append(b);
 }
 update();
}
const storage='sunny-studio-draft';
function save(){localStorage.setItem(storage,JSON.stringify({id:person?.id,text:script.value,scene}))}
function select(p,text,s){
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
$('first').onclick=$('add').onclick=()=>popup('create','新建人物');
script.oninput=()=>{update();save()};
$('clear').onclick=()=>{script.value='';script.oninput();script.focus()};
$('fresh').onclick=$('new').onclick=()=>{page(false);$('clear').click()};
$('import').onclick=()=>$('txt').click();
$('txt').onchange=async e=>{
 const f=e.target.files[0];if(!f)return;e.target.value='';
 const t=f.size>10000?'':(await f.text()).trim();
 if(!t||t.length>120)return fail('请选择 1 至 120 字的 UTF-8 文本。');
 script.value=t;script.oninput();
};
function page(library){
 stop();$('works').hidden=!library;$('desk').hidden=library;
 $(library?'edit':'library').removeAttribute('aria-current');$(library?'library':'edit').setAttribute('aria-current','page');
 if(!library)return;
 const items=$('items');items.replaceChildren();
 for(const j of state.jobs){
  const p=state.people.find(x=>x.id===j.person);if(!p)continue;
  for(const s of Object.keys(j.films).length?Object.keys(j.films):['']){
   const b=document.createElement('button'),t=document.createElement('p'),d=document.createElement('small');
   t.textContent=j.script;d.textContent=[p.name,sceneNames[s]||'配音',j.seconds.toFixed(2)+' s',j.id.slice(4,8).replace(/(..)(..)/,'$1/$2')].join(' · ');
   b.append(picture(p,s),t,d);b.onclick=()=>{page(false);select(p,j.script,s||undefined);save()};items.append(b);
  }
 }
 if(!items.children.length)items.textContent='还没有作品';
}
$('library').onclick=()=>page(true);$('edit').onclick=()=>page(false);
async function run(kind,params,headers,resume){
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
     select(state.people.find(x=>x.id===job.person),job.script,scene);
    }
    save();message();break;
   }
   message((a.step||'准备素材')+'…');await new Promise(r=>setTimeout(r,1100));
  }
 }catch(e){fail(e);return false}
 finally{busy=false;buttons()}
 return true;
}
$('create').onsubmit=async e=>{
 e.preventDefault();const f=new FormData(e.target);modal.close();
 await run('train',f.get('file'),{'X-Name':encodeURIComponent(f.get('name')),'X-Start':f.get('offset')});
};
async function produce(render,reference){
 if(!voice&&!person.hasText&&!reference){
  auto=render;sample.src=media(person.id,'reference');$('words').value='';
  $('words').parentNode.hidden=$('confirm').hidden=false;popup('transcribe','核对人物原声');return;
 }
 if(!voice&&!await run('voice',{person:person.id,script:script.value,reference}))return;
 if(render&&voice&&!film)await run('render',{voice:voice.id,scene});
}
$('confirm').onclick=()=>{
 const t=$('words').value.trim();if(!t){$('words').focus();return}
 modal.close();produce(auto,t);
};
$('speak').onclick=()=>{
 if(!voice)return produce(false);
 const a=document.createElement('a');a.href=media(voice.id,'voice');a.download='Sunny-'+voice.id+'.wav';a.click();
};
$('render').onclick=()=>film?toggle(video):produce(true);
async function boot(){
 if(location.pathname.endsWith('index.html')){
  select(null,'');$('sys').textContent='离线';
  $('setup').textContent='请双击 Start.cmd 启动工作台。';
  $('first').onclick=$('add').onclick=$('person').onclick=()=>$('settings').click();
  return;
 }
 state=await api('state');check();
 const j=state.jobs[0],d=JSON.parse(localStorage.getItem(storage)||'null');
 const p=state.people.find(x=>x.id===(d?.id||j?.person))||state.people[0];
 select(p,d?.text??j?.script,d?.scene||Object.keys(j?.films||{})[0]);
 if(state.task.state==='running')await run(state.task.kind,null,null,state.task);
}
boot().catch(fail);
