"""Sunny Avatar Studio: single-user local jobs, no cloud services."""
from pathlib import Path
import hashlib, json, os, re, secrets, shutil, subprocess as sp, sys, threading, time, wave

ROOT=Path(__file__).resolve().parent
# Public launches never discover a legacy workspace or its environment variable.
PUBLIC=(Path(os.getenv('LOCALAPPDATA',Path.home()))/'Sunny_Avatar_Studio_Community').resolve()
DATA=Path(os.environ.get('SAS_EXPLICIT_HOME',PUBLIC)).resolve()
WORKSPACE=hashlib.sha256(os.path.normcase(str(DATA)).encode('utf8')).hexdigest()[:24]
CFG=DATA/'settings.json'
JOBS=DATA/'jobs'
PEOPLE=DATA/'people'
for p in (DATA,JOBS,PEOPLE):p.mkdir(parents=True,exist_ok=True)
def write(p,d):
    f=p.with_suffix('.tmp');f.write_text(json.dumps(d,ensure_ascii=False,indent=2),'utf8');f.replace(p)
def read(p):
    return json.loads(p.read_text('utf-8-sig'))
if not CFG.exists():
    base=Path(os.getenv('SUNNY_MODELS','C:/ComfyUI-Models' if os.name=='nt' else str(DATA/'models')))
    env=DATA/'runtime'
    write(CFG,dict(python=str(env/'face/Scripts/python.exe'),tts_python=str(env/'voice/Scripts/python.exe'),qwen=str(base/'tts/Qwen3-TTS-12Hz-1.7B-Base'),encoder=str(base/'audio_encoders/wav2vec2-chinese-base_fp16.safetensors')))
cfg=read(CFG)
if DATA==PUBLIC:
    for key_name in ('existing','artist','scene','scene_python'):
        cfg.pop(key_name,None)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def audio_time(p):
    with wave.open(str(p))as f:return f.getnframes()/f.getframerate()
def key():return time.strftime('%Y%m%d%H%M%S')+'-'+secrets.token_hex(4)
def folder(parent,k):
    if not re.fullmatch(r'\d{14}-[a-f0-9]{8}',k):raise ValueError('编号无效')
    p=parent/k
    if not p.is_dir():raise ValueError('没有找到这条记录')
    return p
def profile(k):
    if k=='host' and cfg.get('existing'):return Path(cfg['existing'])
    return folder(PEOPLE,k)
def profiles():
    result=[]
    if cfg.get('existing') and (profile('host')/'model/atlas/camera.json').is_file():
        result.append(dict(id='host',name=cfg.get('artist','我的人物'),studio=bool(cfg.get('scene') and Path(cfg['scene']).is_file())))
    for f in sorted(PEOPLE.glob('*/person.json'),reverse=True):
        result.append(dict(id=f.parent.name,name=read(f)['name'],studio=False))
    return result
def has_engine(exe,modules,extra=''):
    code="import importlib.util as u,sys;sys.path.insert(0,sys.argv[1]);sys.exit(not all(u.find_spec(x) for x in sys.argv[2:]))"
    try:
        return sp.run([exe,'-I','-B','-c',code,extra,*modules],timeout=8,capture_output=True).returncode==0
    except (OSError,sp.TimeoutExpired):
        return False
import functools
@functools.lru_cache(maxsize=1)
def diagnostics():
    return {'FFmpeg':bool(shutil.which('ffmpeg') and shutil.which('ffprobe')),
            '人像引擎':has_engine(cfg['python'],['mediapipe','torch','cv2','scipy','transformers','safetensors']),
            '声音引擎':has_engine(cfg['tts_python'],['qwen_tts','soundfile','torch','torchaudio'],cfg.get('qwen_lib','')),
            '中文语音编码器':Path(cfg['encoder']).is_file(),
            'Qwen3-TTS':(Path(cfg['qwen'])/'config.json').is_file() and any(Path(cfg['qwen']).glob('*.safetensors'))}
def cmd(action,wd,person=None,scene=False):
    exe=cfg['tts_python' if action=='synth' else 'python']
    args=[exe,'-B','-X','utf8',str(ROOT/'engine/worker.py'),action]
    if person:args.append(str(person))
    if scene:args=[cfg.get('scene_python',sys.executable),'-B','-X','utf8',cfg['scene'],str(wd)]
    env=dict(os.environ,SAS_SETTINGS=str(CFG),PYTHONNOUSERSITE='1' if not scene else '0')
    if scene:env.pop('PYTHONNOUSERSITE',None)
    with (wd/'run.log').open('ab')as log:
        ret=sp.run(args,cwd=wd,stdout=log,stderr=sp.STDOUT,env=env).returncode
    if ret:
        tail=(wd/'run.log').read_text('utf8',errors='replace').strip().splitlines()
        raise ValueError((tail[-1] if tail else '处理失败，请检查本机环境。')[:220])
def sample(src,wd,offset):
    if not 0<=offset<=82:raise ValueError('取音起点应在 0 至 82 秒之间。')
    f=wd/'out/ref.wav';f.parent.mkdir(exist_ok=True)
    sp.run(['ffmpeg','-v','error','-nostdin','-n','-ss',str(offset),'-i',str(src),'-t','7','-vn','-ar','24000','-ac','1','-c:a','pcm_s16le',str(f)],check=True)
    if audio_time(f)<4:raise ValueError('参考声音不足四秒，请把取音起点向前调。')
    return f
def video_info(f):
    try:
        meta=json.loads(sp.check_output(['ffprobe','-v','error','-f','mov','-protocol_whitelist','file','-show_streams','-of','json',str(f)]))
    except sp.CalledProcessError:raise ValueError('请使用可解码的 MP4 或 MOV 视频。')
    v=next((x for x in meta['streams'] if x['codec_type']=='video'),None)
    if not v or not any(x['codec_type']=='audio' for x in meta['streams']):raise ValueError('需要包含原声和画面的视频。')
    return v
def create_person(p,info):
    v=video_info(p/'source.mp4')
    if abs(v['width']/v['height']-9/16)>.002 or any(item.get('rotation') for item in v.get('side_data_list',[])):raise ValueError('请先将视频转正并裁为 9:16 竖屏。')
    if float(v.get('duration',90))<44.98:raise ValueError('请用至少 45 秒的 9:16 竖屏原声口播。')
    sample(p/'source.mp4',p,info['start'])
    cmd('train',p)
    write(p/'person.json',info)
def text(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError(f'请输入 1 至 {limit} 个字')
    return value.strip()
def version(person):
    paths=['model/personal/model.pt','model/personal/normalization.npz','model/atlas/camera.json','model/atlas/atlas.json','out/ref.wav','text/ref.txt']
    return [digest(person/q) for q in paths]
def cache_key(person,script):
    weights=[(f.name,f.stat().st_size,f.stat().st_mtime_ns) for f in sorted(Path(cfg['qwen']).rglob('*.safetensors'))]
    return hashlib.sha256(json.dumps([str(person),script,version(person),cfg['qwen'],weights,digest(ROOT/'engine/worker.py')]).encode()).hexdigest()
def summary(p):
    row=read(p/'job.json')
    row['id']=p.name
    return row
def history():
    return [summary(p.parent)for p in sorted(JOBS.glob('*/job.json'),reverse=True)]
def create_voice(p,req):
    pid=req['person'];person=profile(pid);script=text(req['script'],120)
    if pid!='host' and not (person/'text/ref.txt').exists():
        (person/'text').mkdir(exist_ok=True)
        (person/'text/ref.txt').write_text(text(req.get('reference'),250),'utf8')
    signature=cache_key(person,script)
    for row in history():
        wav=JOBS/row['id']/'voice.wav'
        if row['signature']==signature and wav.is_file() and row['hash']==digest(wav):
            return row['id']
    (p/'script.txt').write_text(script,'utf8')
    cmd('synth',p,person)
    write(p/'job.json',dict(script=script,person=pid,signature=signature,seconds=audio_time(p/'voice.wav'),hash=digest(p/'voice.wav'),films={}))
    return p.name
def render(p,req):
    source=folder(JOBS,req['voice'])
    job=summary(source);scene=req['scene'];pid=job['person'];person=profile(pid)
    if scene not in ('portrait','original','studio') or (scene=='studio' and (pid!='host' or not cfg.get('scene'))) or (scene=='portrait' and pid=='host'):raise ValueError('请选择已就绪的场景')
    if scene=='studio' and job['seconds']>11.04:raise ValueError('工作室最长 11.04 秒，请选原镜头或缩短稿件。')
    if job['signature']!=cache_key(person,job['script']) or digest(source/'voice.wav')!=job['hash']:raise ValueError('人物或声音已变更，请重新配音。')
    if not 1<=job['seconds']<=14.72:raise ValueError('配音需在 1 至 14.72 秒内，请分成短句。')
    files=list(sorted((ROOT/'engine').glob('*.py')))+[Path(cfg['encoder'])]
    if scene=='studio':files.append(Path(cfg['scene']))
    if scene=='portrait':
        camera=person/'camera.mp4'
        if digest(camera)!=read(person/'model/atlas/atlas.json')['sha']:raise ValueError('底片已更改，请重新创建人物。')
        files.extend([Path(__file__),camera])
    sig=hashlib.sha256(''.join(digest(f)for f in files).encode()).hexdigest()
    old=job['films'].get(scene)
    if old and sig==old['signature']:
        video=JOBS/old['id']/'preview.mp4'
        if video.is_file() and digest(video)==old['hash']:return source.name
    shutil.copyfile(source/'voice.wav',p/'voice.wav')
    cmd('render',p,person)
    film=p/'preview.mp4'
    if scene=='studio':
        (p/'step.txt').write_text('合成工作室镜头','utf8')
        cmd('scene',p,scene=True)
        film.rename(p/'raw.mp4');(p/'studio.mp4').rename(film)
    if scene=='portrait':
        (p/'step.txt').write_text('还原竖屏构图','utf8')
        raw=p/'raw.mp4';film.rename(raw)
        # The renderer reads 368 frames starting at frame 250 with crop y=220.
        # Restore that crop to precisely the same frames of the original 25 fps plate.
        frames=int(video_info(raw)['nb_frames'])
        filters=(f'[0:v]trim=start_frame=250:end_frame={250+frames},setpts=PTS-STARTPTS[plate];'
                  '[plate][1:v]overlay=0:220:shortest=1:repeatlast=0[v]')
        sp.run(['ffmpeg','-v','error','-nostdin','-n','-i',str(camera),'-i',str(raw),
                '-filter_complex',filters,'-map','[v]','-map','1:a','-c:v','libx264','-threads','4',
                '-preset','fast','-crf','14','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',str(film)],check=True)
    v=video_info(film)
    if abs(float(v['duration'])-job['seconds'])>.041:raise ValueError('音画时长不一致')
    job['films'][scene]=dict(id=p.name,width=v['width'],height=v['height'],hash=digest(film),signature=sig)
    write(source/'job.json',job)
    return source.name
lock=threading.Lock()
active=None
def start(kind,data=None,upload=None):
    global active
    with lock:
        if active and active['state']=='running':raise ValueError('当前任务尚未结束')
        need={'train':['FFmpeg','人像引擎','中文语音编码器'],'voice':['声音引擎','Qwen3-TTS'],'render':['FFmpeg','人像引擎','中文语音编码器']}[kind]
        missing=[k for k in need if not diagnostics().get(k)]
        if missing:raise ValueError('请先配置 '+'、'.join(missing))
        p=(PEOPLE if kind=='train' else JOBS)/key()
        p.mkdir()
        if upload:upload.rename(p/'source.mp4')
        active=dict(state='running',id=p.name,kind=kind)
        def worker(a):
            try:
                if kind=='train':create_person(p,data);result=p.name
                elif kind=='voice':result=create_voice(p,data)
                else:result=render(p,data)
                result=dict(state='done',result=result)
            except Exception as ex:
                result=dict(state='error',message=str(ex)[:260])
            try:write(p/'result.json',result)
            except OSError as exc:result=dict(state='error',message=str(exc))
            with lock:a.update(result)
        threading.Thread(target=worker,args=(active,),daemon=False).start()
        return dict(active)
def state():
    with lock:
        t=dict(active or {})
        if t.get('state')=='running':
            f=(PEOPLE if t['kind']=='train' else JOBS)/t['id']/'step.txt'
            t['step']=f.read_text('utf8')if f.is_file()else '准备素材'
        people=profiles()
        for x in people:x['hasText']=(profile(x['id'])/'text/ref.txt').exists()
        return dict(workspace=WORKSPACE,task=t,people=people,jobs=history(),checks=diagnostics())
