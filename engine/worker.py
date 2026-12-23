"""Local, offline media processes. Each job gets its own current directory."""
import sys, os, json, wave, subprocess as sp, hashlib, shutil, math
from pathlib import Path

job=Path.cwd()
cfg=json.loads(Path(os.environ['SAS_SETTINGS']).read_text('utf-8-sig'))
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',
 OMP_NUM_THREADS='3',MKL_NUM_THREADS='3',OPENBLAS_NUM_THREADS='2',SAS_ENCODER=cfg['encoder'])
def run(*cmd):
    sp.run(['ffmpeg','-nostdin','-v','error','-xerror','-threads','3','-n',*map(str,cmd)],check=True)
def record(f,v):
    Path(f).write_text(json.dumps(v,indent=2,ensure_ascii=False),'utf8')
def note(s):
    print(s,flush=True)
    p=job/'step.tmp';p.write_text(s,'utf8');p.replace(job/'step.txt')
def digest(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def synth(profile):
    if cfg.get('qwen_lib'):sys.path.insert(0,cfg['qwen_lib'])
    import torch, numpy as np, soundfile as sf
    from qwen_tts import Qwen3TTSModel
    if not torch.cuda.is_available():raise ValueError('需要 NVIDIA CUDA 显卡和对应的 PyTorch。')
    if torch.cuda.mem_get_info()[0]<8300*1024**2:raise ValueError('显存不足，请在显卡空闲后重试。')
    note('载入声音模型')
    net=Qwen3TTSModel.from_pretrained(cfg['qwen'],device_map='cuda:0',dtype=torch.bfloat16,attn_implementation='sdpa',local_files_only=True)
    ref=profile/'out/ref.wav'; transcript=(profile/'text/ref.txt').read_text('utf-8-sig').strip()
    script=(job/'script.txt').read_text('utf8').strip()
    torch.manual_seed(20261124)
    note('合成配音')
    prompt=net.create_voice_clone_prompt(ref_audio=str(ref),ref_text=transcript)
    waves,rate=net.generate_voice_clone(text=script,language='Chinese',voice_clone_prompt=prompt)
    a=np.asarray(waves[0]).reshape(-1)
    if rate!=24000 or not np.isfinite(a).all() or not len(a) or np.max(abs(a))<.005:raise ValueError('没有生成有效人声，请检查录音和逐字稿。')
    a*=min(1.,.974/np.max(abs(a)))
    lead_ms=int(cfg.get('lead_silence_ms',100 if isinstance(cfg.get('gnm3dgs'),dict) else 0) or 0)
    if 0<lead_ms<=500:
        a=np.concatenate([np.zeros(int(round(rate*lead_ms/1000.0)),dtype=a.dtype),a])
    sf.write(job/'voice.wav',a,rate,subtype='PCM_16')
    record('voice.json',dict(rate=rate,samples=len(a),reference=digest(ref),script=digest(job/'script.txt'),model=Path(cfg['qwen']).name,seed=20261124))
def model_paths(profile):
    import shape
    root=profile/'model'
    shape.ROOT=root/'personal';shape.SSL=root/'feature';shape.CORPUS=root/'corpus'
    return shape
def features(wav,folder,name,n):
    import audio
    net,r=audio.load();audio.OUT=folder
    audio.extract(net,r['model_sha256'],name,wav,n)
def train():
    import numpy as np,cv2,capture,atlas,calibration
    s=model_paths(job);lib=job/'model/atlas'
    for p in (s.CORPUS,s.ROOT,s.SSL,lib/'provider'):p.mkdir(parents=True,exist_ok=True)
    src=job/'source.mp4'
    note('整理人像和原声')
    run('-i',src,'-t','90','-map','0:v:0','-map','0:a:0','-vf','fps=25:start_time=0,scale=720:1280,setsar=1',
        '-c:v','libx264','-threads','3','-preset','veryfast','-crf','14','-pix_fmt','yuv420p','-ac','1','-ar','24000','-c:a','aac',job/'camera.mp4')
    f=job/'camera.mp4'
    n=int(sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=nb_frames','-of','csv=p=0',str(f)]))
    if n<1125:raise ValueError('请用至少 45 秒的 9:16 竖屏原声口播。')
    note('跟踪眼睛和嘴唇')
    capture.HERE=s.CORPUS
    capture.extract(dict(episode='camera',camera_named_file=str(f),video=dict(duration=n/25,width=720,height=1280)))
    d=np.load(s.CORPUS/'camera.npz'); pts=d['landmarks'];valid=d['valid']
    # The source is normalised to the same optical crop used in the original engine.
    mask=valid & np.isfinite(pts).all((1,2))
    mask &= ((pts[:,[13,14,61,291],1]>.21)&(pts[:,[13,14,61,291],1]<.675)).all(1)
    if not mask[250:618].all(): raise ValueError('第 10 至 25 秒需保持正脸，嘴唇在画面中间，不要切镜。')
    ids=np.flatnonzero(mask & (np.arange(n)>=650))
    blocks=np.split(ids,np.flatnonzero(np.diff(ids)>1)+1); spans=max(blocks,key=len)
    if len(spans)<250:raise ValueError('第 26 秒之后需要连续 10 秒以上清晰正脸。')
    note('分析原声')
    features(s.CORPUS/'camera.wav',s.SSL,'camera',n)
    x=np.load(s.SSL/'camera.npy')
    # Keep the first ten seconds separate for validation. Do not fit the display interval.
    for name,sl in [('validation',slice(0,245)),('training',slice(650,n))]:
        if mask[sl].sum()<125:raise ValueError('开头或后段可用的单人正脸不足。')
        np.savez(s.CORPUS/(name+'.npz'),landmarks=pts[sl],valid=mask[sl],width=720,height=1280)
        np.save(s.SSL/(name+'.npy'),x[sl])
    note('学习个人口型')
    s.train()
    note('提取连续嘴形')
    atlas.CORPUS=s.CORPUS
    q,yp,M,_=atlas.map_video()
    crop='crop=720:694:0:220,setsar=1'
    dst=lib/'provider/source.mp4'
    run('-i',f,'-vf','trim=start_frame=250:end_frame=618,setpts=PTS-STARTPTS,'+crop,'-an','-c:v','libx264','-threads','3','-crf','13','-pix_fmt','yuv420p',dst)
    cap=cv2.VideoCapture(str(f));patches=np.lib.format.open_memmap(lib/'patches.npy',mode='w+',shape=(len(spans),116,192,3),dtype='u1')
    try:
        for i in range(int(spans[-1])+1):
            ok,frame=cap.read()
            if not ok:raise ValueError('原片解码不完整')
            if i>=spans[0]:patches[i-spans[0]]=cv2.warpAffine(frame[220:914],M[i],(192,116),flags=cv2.INTER_CUBIC)
    finally:cap.release()
    patches.flush();del patches
    np.savez(lib/'atlas.npz',q=q,yp=yp,M=M,spans=spans)
    record(lib/'atlas.json',dict(sha=digest(f),base=str(dst),atlas_sha=digest(lib/'patches.npy'),map_sha=digest(lib/'atlas.npz'),atlas_size=len(spans)))
    os.chdir(lib);calibration.TRAINED=s.ROOT;calibration.prepare(s)
    run('-i',dst,'-frames:v','1','-q:v','2',job/'poster.jpg')
    record(job/'trained.json',dict(frames=n,training=int(mask[650:].sum()),mouth=len(spans),weights=digest(s.ROOT/'model.pt')))
def render(profile):
    import numpy as np, sequence
    s=model_paths(profile)
    lib=profile/'model/atlas';wav=job/'voice.wav'
    with wave.open(str(wav)) as w:
        n=math.ceil(w.getnframes()/960)
        if w.getframerate()!=24000 or w.getnchannels()!=1 or w.getsampwidth()!=2:raise ValueError('配音需为单声道 24 kHz PCM。')
        if not 25<=n<=368:raise ValueError('配音需在 1 至 14.72 秒内，请分成短句。')
        raw=w.readframes(n*960)
    with wave.open(str(job/'driver.wav'),'wb')as w:
        w.setparams((1,2,24000,n*960,'NONE',''));w.writeframes(raw.ljust(n*1920,b'\0'))
    note('对齐语音与画面')
    folder=job/'take';folder.mkdir()
    features(job/'driver.wav',folder,'take',n)
    weights=digest(s.ROOT/'model.pt')
    camera=json.loads((lib/'camera.json').read_text('utf-8-sig'))
    if weights!=camera['frozen_weights'] or digest(lib/'camera.npz')!=camera['sha']:raise ValueError('人物参数已变化，请重新建档。')
    sequence.HERE=job;sequence.LIB=lib;sequence.TRAINED=s.ROOT
    sequence.FEATURE=s.SSL/'camera.npy'
    if not sequence.FEATURE.exists():
        choices=list((lib/'acoustic/chinese-ssl').glob('*.npy'))
        if len(choices)!=1:raise ValueError('没有唯一匹配的训练声源。')
        sequence.FEATURE=choices[0]
    y,p=s.run(s.load(),np.load(folder/'take.npy').astype('f'))
    np.savez_compressed(folder/'speech.npz',shape=y,closed_probability=p,closed_cut=np.load(s.ROOT/'normalization.npz')['cut'],ids=s.IDS,fps=25)
    note('匹配口型并合成视频')
    os.chdir(lib)
    sequence.focus('take','dryvoice')
    o=folder/'dryvoice';meta=json.loads((o/'render.json').read_text('utf8'))
    if meta['fit_sha']!=weights or meta['sha_driver']!=digest(job/'driver.wav') or meta['max_diff_outside_before_encode']!=0 or meta['frames']!=n:raise ValueError('合成校验失败。')
    run('-i',o/'speaker.mp4','-map','0:v','-map','0:a','-f','null','-')
    shutil.copyfile(o/'speaker.mp4',job/'preview.mp4')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('请关闭 Python 优化模式。')
    action=sys.argv[1]
    if action=='train':train()
    else:{'render':render,'synth':synth}[action](Path(sys.argv[2]))
