"""Sunny Avatar Studio: single-user local jobs, no cloud services."""
from pathlib import Path
from functools import lru_cache
from tempfile import TemporaryDirectory
import ast, hashlib, json, os, re, secrets, shutil, subprocess as sp, sys, threading, time, wave
import unicodedata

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
@lru_cache(maxsize=1)
def runtime_checks():
    return {'FFmpeg':bool(shutil.which('ffmpeg') and shutil.which('ffprobe')),
            '人像引擎':has_engine(cfg['python'],['mediapipe','torch','cv2','scipy','transformers','safetensors']),
            '声音引擎':has_engine(cfg['tts_python'],['qwen_tts','soundfile','torch','torchaudio'],cfg.get('qwen_lib',''))}


@lru_cache(maxsize=64)
def _tensor_extent(path,stamp):
    # Inspect the header, not the multi-GB tensor data. This detects a
    # truncated download or a Git LFS pointer, not the identity of a model.
    size=stamp[0]
    with path.open('rb') as stream:
        length=int.from_bytes(stream.read(8),'little')
        if not 2<=length<=min(size-9,100_000_000):
            return False
        header=json.loads(stream.read(length))
    if not isinstance(header,dict):
        return False
    end=max((v['data_offsets'][1] for k,v in header.items() if k!='__metadata__'),default=0)
    return type(end) is int and end>0 and 8+length+end==size


def tensor_present(path):
    try:
        return path.is_file() and _tensor_extent(path,file_stamp(path))
    except (OSError,ValueError,KeyError,TypeError,IndexError,RecursionError):
        return False


def weights_present(folder):
    model=folder/'model.safetensors'
    if model.exists():
        return tensor_present(model)
    index=read(folder/'model.safetensors.index.json')
    shards=set(index['weight_map'].values())
    return bool(shards) and all(isinstance(name,str) and Path(name).name==name
                                and name.endswith('.safetensors')
                                and tensor_present(folder/name) for name in shards)


def voice_issue(folder):
    part='config.json'
    try:
        config=read(folder/part)
        if not isinstance(config,dict) or config.get('tts_model_type')!='base':
            return '请选择支持声音克隆的 Qwen3-TTS Base 模型。'
        for part in ('generation_config.json','preprocessor_config.json',
                     'speech_tokenizer/config.json','speech_tokenizer/preprocessor_config.json'):
            if not isinstance(read(folder/part),dict):
                raise ValueError()
        if (folder/'tokenizer.json').is_file():
            part='tokenizer.json'
            if not (folder/part).stat().st_size:
                raise ValueError()
        else:
            for part in ('vocab.json','merges.txt'):
                if not (folder/part).is_file() or not (folder/part).stat().st_size:
                    raise ValueError()
        for part,directory in [('主模型',folder),('speech_tokenizer',folder/'speech_tokenizer')]:
            if not weights_present(directory):
                raise ValueError()
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError):
        return f'Qwen3-TTS 文件缺失或不完整，请检查 {part}。'
    return ''


GNM3DGS_PROFILE_FILES=('model/gnm3dgs/audio2gnm_ens.pt','model/gnm3dgs/gnm_3dgs_model.pt',
                       'model/gnm3dgs/base_fit.npz','model/gnm3dgs/base_plate.mp4')


def gnm3dgs_config():
    g=cfg.get('gnm3dgs')
    return g if isinstance(g,dict) else None


def gnm3dgs_ready():
    g=gnm3dgs_config()
    if not g:
        return False
    py_exe=g.get('python')
    gnm_head=g.get('gnm_head')
    hubert=g.get('hubert')
    if not all(isinstance(v,str) and v for v in (py_exe,gnm_head,hubert)):
        return False
    if not (Path(py_exe).is_file() and Path(gnm_head).is_file() and (Path(hubert)/'config.json').is_file()):
        return False
    return tensor_present(Path(cfg['encoder'])) and has_engine(py_exe,['torch','gsplat','transformers','safetensors','cv2','scipy'])


def gnm3dgs_profile_files(person):
    files=[person/rel for rel in GNM3DGS_PROFILE_FILES]
    return files if all(f.is_file() and f.stat().st_size>0 for f in files) else []


def diagnostics(*,with_issue=False):
    issue=voice_issue(Path(cfg['qwen']))
    checks={**runtime_checks(),'中文语音编码器':tensor_present(Path(cfg['encoder'])),
            'Qwen3-TTS':not issue}
    if gnm3dgs_config() is not None:
        checks['GNM-3DGS 引擎']=gnm3dgs_ready()
    return (checks,issue) if with_issue else checks
def cmd(action,wd,person=None,scene=False):
    exe=cfg['tts_python' if action=='synth' else 'python']
    args=[exe,'-B','-X','utf8',str(ROOT/'engine/worker.py'),action]
    if action=='align':
        args=[cfg['alignment']['python'],'-B','-X','utf8',str(ROOT/'engine/align.py')]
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
    manifest=p/'model/atlas/atlas.json'
    atlas=read(manifest)
    atlas['base_sha']=digest(manifest.parent/'provider/source.mp4')
    write(manifest,atlas)
    write(p/'person.json',info)
def text(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError(f'请输入 1 至 {limit} 个字')
    return value.strip()
VISUAL_FILES=('model/personal/model.pt','model/personal/normalization.npz',
              'model/atlas/camera.json','model/atlas/atlas.json')


def file_stamp(path):
    stat=path.stat()
    return stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns,stat.st_ino


@lru_cache(maxsize=256)
def stamped_digest(path,stamp):
    return digest(path)


def content_hash(path):
    return stamped_digest(path,file_stamp(path))


def qwen_package(root):
    files=[root/'qwen_tts.py',*(root/'qwen_tts').rglob('*.py')]
    for distribution in ('qwen_tts','qwen-tts'):
        files.extend(root.glob(f'{distribution}-*.dist-info/METADATA'))
    return [(f.relative_to(root).as_posix(),content_hash(f)) for f in sorted(files) if f.is_file()]


def voice_environment():
    # The worker reads settings.json while this process keeps its startup settings.
    settings=read(CFG)
    if any(settings.get(k)!=cfg.get(k) for k in ('tts_python','qwen','qwen_lib')):
        raise ValueError('配音设置已修改，请重启工作台。')
    model=Path(cfg['qwen'])
    runtime=Path(cfg['tts_python'])
    library=cfg.get('qwen_lib') or ''
    files=[]
    for path in sorted(model.rglob('*')):
        suffix=path.suffix.lower()
        if suffix in ('.safetensors','.bin','.pt','.pth') and path.is_file():
            identity=file_stamp(path)
        elif suffix in ('.json','.txt','.model','.tiktoken') and path.is_file():
            identity=content_hash(path)
        else:
            continue
        files.append((path.relative_to(model).as_posix(),identity))
    env=runtime.parent.parent if runtime.parent.name.lower() in ('scripts','bin') else runtime.parent
    sites=[env/'Lib/site-packages',*sorted((env/'lib').glob('python*/site-packages'))]
    if library:sites.insert(0,Path(library))
    code=[(str(root),qwen_package(root)) for root in sites]
    # The worker also renders video. Visual changes there do not affect TTS.
    tree=ast.parse((ROOT/'engine/worker.py').read_text('utf8'))
    synth=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='synth')
    return (cfg['qwen'],str(runtime),file_stamp(runtime),library,code,files,ast.dump(synth))


def voice_reference(person):
    return str(person),content_hash(person/'out/ref.wav'),content_hash(person/'text/ref.txt')


def cache_key(script,reference,environment):
    return hashlib.sha256(json.dumps([script,reference,environment]).encode()).hexdigest()


def wave_matches(path,row,hash_file=digest):
    try:
        if hash_file(path)!=row.get('hash'):
            return False
        with wave.open(str(path)) as wav:
            return (wav.getnchannels(),wav.getsampwidth(),wav.getframerate())==(1,2,24000) and wav.getnframes()>0
    except (OSError,EOFError,wave.Error):
        return False


def summary(p):
    row=read(p/'job.json')
    row['id']=p.name
    return row
def history():
    return [summary(p.parent)for p in sorted(JOBS.glob('*/job.json'),reverse=True)]
def voice_status(rows,people):
    references={}
    try:
        environment=voice_environment() if rows else None
    except (OSError,ValueError):
        environment=None
    for row in rows:
        row['voiceReady']=wave_matches(JOBS/row['id']/'voice.wav',row,content_hash)
        pid=row['person']
        if environment is not None and pid in people and pid not in references:
            try:references[pid]=voice_reference(profile(pid))
            except (OSError,ValueError):references[pid]=None
        reference=references.get(pid)
        row['voiceCurrent']=bool(row['voiceReady'] and reference
                                 and row.get('signature')==cache_key(row['script'],reference,environment))


def create_voice(p,req):
    pid=req['person'];person=profile(pid);script=text(req['script'],120)
    if pid!='host' and not (person/'text/ref.txt').exists():
        (person/'text').mkdir(exist_ok=True)
        (person/'text/ref.txt').write_text(text(req.get('reference'),250),'utf8')
    signature=cache_key(script,voice_reference(person),voice_environment())
    for row in history():
        wav=JOBS/row['id']/'voice.wav'
        if (row['person']==pid and row.get('signature')==signature and wave_matches(wav,row)):
            return row['id']
    (p/'script.txt').write_text(script,'utf8')
    cmd('synth',p,person)
    if signature!=cache_key(script,voice_reference(person),voice_environment()):
        raise ValueError('配音时声音素材或设置有改动，请重新配音。')
    write(p/'job.json',dict(script=script,person=pid,signature=signature,seconds=audio_time(p/'voice.wav'),hash=digest(p/'voice.wav'),films={}))
    return p.name
@lru_cache(maxsize=16)
def legacy_plate_hash(camera, camera_hash):
    """Recreate the original crop once per verified camera, without editing a profile."""
    with TemporaryDirectory() as tmp:
        expected=Path(tmp)/'source.mp4'
        sp.run(['ffmpeg','-nostdin','-v','error','-xerror','-threads','3','-n',
                '-i',str(camera),'-vf','trim=start_frame=250:end_frame=618,'
                'setpts=PTS-STARTPTS,crop=720:694:0:220,setsar=1','-an',
                '-c:v','libx264','-threads','3','-crf','13','-pix_fmt','yuv420p',
                str(expected)],check=True)
        if digest(camera)!=camera_hash:
            raise ValueError('原片在核对时被修改。')
        return digest(expected)


def verified_assets(person):
    """Check actual community-profile inputs even on a film cache hit."""
    lib=person/'model/atlas'
    atlas=read(lib/'atlas.json')
    calibration=read(lib/'camera.json')
    feature=person/'model/feature/camera.npy'
    inputs=[
        (person/'camera.mp4',atlas['sha']),
        (lib/'atlas.npz',atlas['map_sha']),
        (lib/'patches.npy',atlas['atlas_sha']),
        (lib/'camera.npz',calibration['sha']),
        (feature,calibration['audio_encoder_features']),
    ]
    base=lib/'provider/source.mp4'
    if (Path(atlas['base']).resolve()!=base.resolve() or not base.is_file()
            or any(not path.is_file() or digest(path)!=expected for path,expected in inputs)):
        raise ValueError('人物素材已变更或缺失，请重新创建人物。')
    expected=atlas.get('base_sha')
    if expected is None:
        expected=legacy_plate_hash(person/'camera.mp4',atlas['sha'])
    if digest(base)!=expected:
        raise ValueError('出镜底片与人物档案不符。请恢复原底片，或用当前环境重新建档。')
    return [base,feature.with_suffix('.json')]


ALIGNMENT_FILES=('model.pt','am.mvn','config.yaml','tokens.json','configuration.json','seg_dict')


def alignment_inputs(script):
    cfg_a=cfg.get('alignment')
    if cfg_a is None:return '',[]
    chars=''.join(c for c in script if not c.isspace() and not unicodedata.category(c).startswith('P'))
    # A transcript with numbers or mixed languages needs verbalisation.
    # Do not silently drop these words and align the remainder.
    if not re.fullmatch(r'[\u4e00-\u9fff]+',chars):return '',[]
    if not isinstance(cfg_a,dict) or not cfg_a.get('model') or not cfg_a.get('python'):
        raise ValueError('请配置中文对齐模型和解释器。')
    model=Path(cfg_a['model'])
    files=[model/x for x in ALIGNMENT_FILES]
    if not all(f.is_file() and f.stat().st_size for f in files+[Path(cfg_a['python'])]):
        raise ValueError('中文对齐环境或模型缺失，请检查配置。')
    return chars,files


def timing_mode():
    # Checking the files is cheap. The offline worker validates the output
    # against the actual script and waveform when a take is requested.
    try:
        return 'fa-zh' if alignment_inputs('中文')[0] else 'audio'
    except (ValueError,TypeError,OSError):
        return 'missing'


def portrait_interval(meta, frames, raw_hash):
    start, end = meta.get('plate_start'), meta.get('plate_end')
    if (type(start) is not int or type(end) is not int
            or not 250 <= start < end <= 618 or end-start != frames
            or meta.get('output') != raw_hash):
        raise ValueError('出镜画面与原片帧号不一致，请重新生成。')
    return start, end


def portrait_mask(path, expected):
    header=b'P5\n720 694\n255\n'
    try:
        with path.open('rb') as file:
            blob=file.read(len(header)+720*694+1)
    except OSError as exc:
        raise ValueError('竖屏合成缺少本次口型遮罩，请重新生成。') from exc
    pixels=blob[len(header):]
    if (not blob.startswith(header) or len(pixels)!=720*694 or b'\x00' not in pixels
            or b'\xff' not in pixels or hashlib.sha256(blob).hexdigest()!=expected):
        raise ValueError('竖屏合成的口型遮罩校验失败，请重新生成。')
    return pixels


def portrait_color_filter(plate):
    # Match measured SDR tags without assuming a color matrix for untagged or HDR media.
    allowed={
        'color_space': ('colorspace', ('bt709','smpte170m','bt470bg','smpte240m')),
        'color_primaries': ('color_primaries', ('bt709','smpte170m','bt470bg','smpte240m')),
        'color_transfer': ('color_trc', ('bt709','smpte170m','smpte240m','iec61966-2-1')),
        'color_range': ('range', ('tv','pc')),
    }
    for key in ('color_space','color_primaries','color_transfer'):
        value=plate.get(key)
        if value not in (None,'unknown','unspecified',*allowed[key][1]):
            return ''
    tags=[f'{option}={plate[key]}' for key,(option,values) in allowed.items() if plate.get(key) in values]
    # The renderer encodes BGR to limited-range YUV. Convert sample values for a full-range plate.
    scale=',scale=in_range=tv:out_range=pc' if plate.get('color_range')=='pc' else ''
    return scale+(',setparams='+':'.join(tags) if tags else '')


def compose_portrait(camera, raw, film, meta, mask):
    # The 694px crop and its surroundings must share one 25 fps clock.
    frames=int(video_info(raw)['nb_frames'])
    start,end=portrait_interval(meta,frames,digest(raw))
    pixels=portrait_mask(mask,meta.get('portrait_mask_sha256'))
    colors=portrait_color_filter(video_info(camera))
    filters=(f'[0:v]trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS[plate];'
             f'[1:v]setpts=PTS-STARTPTS{colors}[render];'
             '[render][2:v]alphamerge=eof_action=repeat[local];'
             '[plate][local]overlay=0:220:shortest=1:repeatlast=0:alpha=straight[v]')
    sp.run(['ffmpeg','-v','error','-nostdin','-n','-i',str(camera),'-i',str(raw),
            '-f','rawvideo','-pixel_format','gray','-video_size','720x694','-framerate','25','-i','pipe:0',
            '-filter_complex',filters,'-map','[v]','-map','1:a','-c:v','libx264','-threads','4',
            '-preset','fast','-crf','14','-pix_fmt','yuv420p','-fps_mode','passthrough',
            '-c:a','copy','-movflags','+faststart',str(film)],input=pixels,check=True)
    v=video_info(film)
    if int(v['nb_frames'])!=frames or v.get('avg_frame_rate')!='25/1':
        raise ValueError('竖屏合成帧数或帧率不一致，请重新生成。')
    return v


def render(p,req):
    source=folder(JOBS,req['voice'])
    job=summary(source);scene=req['scene'];pid=job['person'];person=profile(pid)
    if scene not in ('portrait','original','studio') or (scene=='studio' and (pid!='host' or not cfg.get('scene'))) or (scene=='portrait' and pid=='host'):raise ValueError('请选择已就绪的场景')
    if scene=='studio' and job['seconds']>11.04:raise ValueError('工作室最长 11.04 秒，请选原镜头或缩短稿件。')
    old=job['films'].get(scene)
    if not wave_matches(source/'voice.wav',job):raise ValueError('原配音已变更或缺失，请重新配音。')
    if not (old and req.get('frozen') is True):
        try:
            current=cache_key(job['script'],voice_reference(person),voice_environment())
        except OSError:
            current=None
        if current is None or current!=job.get('signature'):
            raise ValueError('人物原声或配音设置已变更，请重新配音。')
    if not 1<=job['seconds']<=14.72 and not gnm3dgs_profile_files(person):raise ValueError('配音需在 1 至 14.72 秒内，请分成短句。')
    gfiles=gnm3dgs_profile_files(person)
    if gfiles and gnm3dgs_ready() and scene in ('portrait','original'):
        gcfg=gnm3dgs_config()
        g_code=list(sorted((ROOT/'engine/gnm3dgs').glob('*.py')))
        g_inputs=[job['hash'],scene,*(digest(f) for f in g_code+gfiles+[Path(cfg['encoder']),Path(gcfg['gnm_head'])])]
        sig=hashlib.sha256(json.dumps(g_inputs).encode()).hexdigest()
        if old and sig==old['signature']:
            video=JOBS/old['id']/'preview.mp4'
            if video.is_file() and digest(video)==old['hash']:return source.name
        shutil.copyfile(source/'voice.wav',p/'voice.wav')
        if digest(p/'voice.wav')!=job['hash']:raise ValueError('原配音已变更，请重新配音。')
        film=p/'preview.mp4'
        args=[gcfg['python'],'-B','-X','utf8','-m','engine.gnm3dgs.pipeline','render',
              '--audio',str(p/'voice.wav'),'--out',str(film),'--person-dir',str(person),
              '--step-file',str(p/'step.txt')]
        if scene=='original':args.append('--crop-1080x1040')
        env=dict(os.environ,SAS_SETTINGS=str(CFG),PYTHONPATH=str(ROOT),PYTHONNOUSERSITE='1')
        with (p/'run.log').open('ab') as log:
            ret=sp.run(args,cwd=p,stdout=log,stderr=sp.STDOUT,env=env).returncode
        if ret:
            tail=(p/'run.log').read_text('utf8',errors='replace').strip().splitlines()
            raise ValueError((tail[-1] if tail else 'GNM-3DGS 渲染失败，请检查日志。')[:220])
        v=video_info(film)
        if abs(float(v['duration'])-job['seconds'])>.06:raise ValueError('音画时长不一致')
        job['films'][scene]=dict(id=p.name,width=v['width'],height=v['height'],hash=digest(film),signature=sig,alignment='gnm3dgs')
        write(source/'job.json',job)
        return source.name
    files=list(sorted((ROOT/'engine').glob('*.py')))+[Path(cfg['encoder']),*(person/f for f in VISUAL_FILES)]
    if scene=='studio':files.append(Path(cfg['scene']))
    if pid!='host':
        files.extend(verified_assets(person))
    if scene=='portrait':
        camera=person/'camera.mp4'
        files.append(Path(__file__))
    chars,models=alignment_inputs(job['script']) if pid!='host' else ('',[])
    setup=json.dumps(cfg.get('alignment'),sort_keys=True) if chars else ''
    render_inputs=[job['hash'],job['script'],setup,*(digest(f) for f in files+models)]
    sig=hashlib.sha256(json.dumps(render_inputs).encode()).hexdigest()
    if old and sig==old['signature']:
        video=JOBS/old['id']/'preview.mp4'
        if video.is_file() and digest(video)==old['hash']:return source.name
    shutil.copyfile(source/'voice.wav',p/'voice.wav')
    if digest(p/'voice.wav')!=job['hash']:raise ValueError('原配音已变更，请重新配音。')
    if chars:
        (p/'step.txt').write_text('核对中文起音','utf8')
        (p/'align.txt').write_text(chars,'utf8')
        cmd('align',p)
        if not (p/'timing.json').is_file():raise ValueError('没有生成逐字时间。')
    cmd('render',p,person)
    manifest=p/'take/dryvoice/render.json'
    meta=read(manifest) if manifest.is_file() else {}
    mode=meta.get('timing_mode')
    if mode not in ('fa-zh','audio','insufficient'):
        mode='fa-zh' if chars else 'audio'
    film=p/'preview.mp4'
    if scene=='studio':
        (p/'step.txt').write_text('合成工作室镜头','utf8')
        cmd('scene',p,scene=True)
        film.rename(p/'raw.mp4');(p/'studio.mp4').rename(film)
    if scene=='portrait':
        (p/'step.txt').write_text('还原竖屏构图','utf8')
        raw=p/'raw.mp4';film.rename(raw)
        v=compose_portrait(camera,raw,film,meta,manifest.with_name('portrait-mask.pgm'))
    else:
        v=video_info(film)
    if abs(float(v['duration'])-job['seconds'])>.041:raise ValueError('音画时长不一致')
    job['films'][scene]=dict(id=p.name,width=v['width'],height=v['height'],hash=digest(film),signature=sig,alignment=mode)
    write(source/'job.json',job)
    return source.name
lock=threading.Lock()
active=None
def start(kind,data=None,upload=None):
    global active
    with lock:
        if active and active['state']=='running':raise ValueError('当前任务尚未结束')
        need={'train':['FFmpeg','人像引擎','中文语音编码器'],'voice':['声音引擎','Qwen3-TTS'],'render':['FFmpeg','人像引擎','中文语音编码器']}[kind]
        checks,issue=diagnostics(with_issue=True)
        missing=[k for k in need if not checks.get(k)]
        if missing==['Qwen3-TTS']:
            raise ValueError(issue)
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
        jobs=history()
        voice_status(jobs,{x['id'] for x in people})
        checks,issue=diagnostics(with_issue=True)
        return dict(workspace=WORKSPACE,task=t,people=people,jobs=jobs,checks=checks,timing=timing_mode(),
                    voiceIssue=issue)
