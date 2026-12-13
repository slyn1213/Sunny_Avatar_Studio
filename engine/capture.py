"""Build episode-disjoint, camera-clocked speech-motion training records on CPU."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
import subprocess
import wave
import numpy as np

HERE=Path(__file__).resolve().parent
FPS=25

def sha(file):
    with file.open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()

def extract(row):
    import cv2
    import mediapipe as mp
    cv2.setNumThreads(1)
    tag=row['episode']; src=Path(row['camera_named_file'])
    dst=HERE/(tag+'.npz'); audio=HERE/(tag+'.wav'); receipt=HERE/(tag+'.json')
    signature=sha(src)
    if receipt.is_file():
        old=json.loads(receipt.read_text('utf8'))
        if old['source_sha256']==signature and old['extractor_sha256']==sha(Path(__file__)) and old['data_sha256']==sha(dst) and old['audio_sha256']==sha(audio):
            return old
        raise ValueError('Conflicting retained result '+tag)
    if dst.exists() or audio.exists(): raise ValueError('Incomplete prior record '+tag)
    w,h=360,640
    ff=['ffmpeg','-nostdin','-loglevel','error','-threads','2','-filter_threads','1','-copyts','-start_at_zero','-i',str(src)]
    tmpaudio=audio.with_suffix('.part.wav')
    subprocess.run(ff+['-map','0:a:0','-vn','-af','aresample=16000:first_pts=0','-ac','1','-c:a','pcm_s16le','-y',str(tmpaudio)],check=True)
    stream=subprocess.Popen(ff+['-map','0:v:0','-an','-vf','fps=25:start_time=0,scale=360:640','-pix_fmt','rgb24','-threads','1','-f','rawvideo','-'],stdout=subprocess.PIPE)
    coords=[]; quality=[]; changes=[]; samples=[]; previous=None
    count=w*h*3
    try:
        with mp.solutions.face_mesh.FaceMesh(static_image_mode=False,max_num_faces=2,refine_landmarks=False,min_detection_confidence=.6,min_tracking_confidence=.6) as mesh:
            while True:
                buf=stream.stdout.read(count)
                if not buf:break
                if len(buf)!=count:raise OSError('Partial frame '+tag)
                frame=np.frombuffer(buf,dtype=np.uint8).reshape(h,w,3)
                small=cv2.resize(cv2.cvtColor(frame,cv2.COLOR_RGB2GRAY),(45,80),interpolation=cv2.INTER_AREA)
                changes.append(float(np.abs(small.astype(np.int16)-previous).mean()) if previous is not None else 0.)
                previous=small.astype(np.int16)
                idx=len(coords)
                if idx%750==250:samples.append(cv2.resize(cv2.cvtColor(frame,cv2.COLOR_RGB2BGR),(135,240)))
                faces=mesh.process(frame).multi_face_landmarks or []
                if len(faces)==1:
                    xy=np.asarray([(pt.x,pt.y) for pt in faces[0].landmark],np.float32)
                    px=xy*np.array([w,h],np.float32)
                    eye=px[263]-px[33]; span=np.linalg.norm(eye);mid=(px[33]+px[263])/2
                    usable=(np.isfinite(xy).all() and (xy[[10,152,61,291]]>.01).all() and (xy[[10,152,61,291]]<.99).all()
                            and span>20 and abs(float((px[1]-mid)@eye))/max(1,float(span**2))<.42)
                else:
                    xy=np.full((468,2),np.nan,np.float32);usable=False
                coords.append(xy);quality.append(usable)
        if stream.wait()!=0:raise OSError('Video decode failed '+tag)
    finally:
        stream.stdout.close()
        if stream.poll() is None:stream.terminate();stream.wait()
    lm=np.array(coords);valid=np.array(quality,dtype=bool)
    expected=float(row['video']['duration'])*FPS
    if abs(len(valid)-expected)>2:raise ValueError((tag,len(valid),expected))
    cuts=np.nonzero(np.array(changes)>22)[0]
    for idx in cuts: valid[max(0,idx-4):idx+5]=False
    with wave.open(str(tmpaudio)) as wav:
        if (wav.getframerate(),wav.getnchannels(),wav.getsampwidth())!=(16000,1,2):raise ValueError('Bad PCM')
        samples_in_audio=wav.getnframes()
    valid[np.arange(len(valid))*640+640>samples_in_audio]=False
    if samples:cv2.imwrite(str(HERE/(tag+'-sample.jpg')),np.hstack(samples))
    tmp=dst.with_suffix('.part.npz')
    np.savez_compressed(tmp,landmarks=lm,valid=valid,fps=FPS,width=int(row['video']['width']),height=int(row['video']['height']),source_path=str(src),audio_path=str(audio),start_time=0.)
    tmpaudio.replace(audio);tmp.replace(dst)
    result=dict(episode=tag,source=str(src),source_sha256=signature,extractor_sha256=sha(Path(__file__)),
        data_sha256=sha(dst),audio_sha256=sha(audio),frames=len(valid),frames_after_geometry_and_cut_filter=int(valid.sum()),shot_cut_guesses=cuts.tolist(),
        role='held_out_episode' if tag=='validation' else 'training_candidate',
        label_definition='Normalized photographed 2D x/y landmarks. Single detected face, in-frame lips/chin, eye distance and pose checks; unsupervised cut guard. Geometry validity alone does not verify sound sync, identity, or original unedited speed.')
    receipt.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
    return result
