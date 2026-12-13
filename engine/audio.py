import os
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['OMP_NUM_THREADS']='4';os.environ['MKL_NUM_THREADS']='4'
from pathlib import Path
import sys,json,time,hashlib
import numpy as np, torch
from safetensors.torch import load_file
from transformers import Wav2Vec2Config,Wav2Vec2Model
WEIGHT=Path(os.environ['SAS_ENCODER'])
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load():
 torch.set_num_threads(4);torch.set_num_interop_threads(1)
 config=Wav2Vec2Config(hidden_size=768,num_hidden_layers=12,num_attention_heads=12,feat_extract_norm='group',conv_bias=False,do_stable_layer_norm=False,hidden_dropout=0.,activation_dropout=0.,attention_dropout=0.,feat_proj_dropout=0.,mask_time_prob=.05)
 model=Wav2Vec2Model(config).cpu().float().eval();state=load_file(str(WEIGHT),device='cpu');state={k[len('wav2vec2.'):]:v.float() for k,v in state.items() if k.startswith('wav2vec2.')}
 result=model.load_state_dict(state,strict=True);model.requires_grad_(False)
 return model,dict(status='EXACT_WEIGHT_LOAD_CPU',missing=list(result.missing_keys),unexpected=list(result.unexpected_keys),model_sha256=sha(WEIGHT),parameter_count=sum(p.numel() for p in model.parameters()),config=config.to_dict(),processor='16k mono float32 PCM [-1,1], do_normalize=False verified in installed Comfy base-model loader; no tokenizer needed',selected_hidden_state=6,selected_layer='output after transformer layer6, fixed before holdout extraction')

import subprocess
FF="ffmpeg"
def audio(path):
 raw=subprocess.run([str(FF),'-v','error','-i',str(path),'-ac','1','-ar','16000','-f','f32le','-'],capture_output=True,check=True).stdout
 return np.frombuffer(raw,'<f4').copy()
def extract(model,model_sha,tag,wav,nframes):
 dst=OUT/(tag+'.npy'); receipt=OUT/(tag+'.json');timedst=OUT/(tag+'-times.npy');source_hash=sha(wav)
 if receipt.exists():
  r=json.loads(receipt.read_text('utf8'))
  assert r['input_sha256']==source_hash and r['model_sha256']==model_sha and r['feature_sha256']==sha(dst)
  print(tag,'reused',flush=True);return r
 started=time.time();waveform=audio(wav);times=np.arange(nframes,dtype='f8')/25.;features=np.empty((nframes,768),'f4');chunks=[]
 core_frames=250;halo=16000
 with torch.inference_mode():
  for first in range(0,nframes,core_frames):
   stop=min(nframes,first+core_frames);start_sample=first*640-halo;end_sample=(first+core_frames)*640+halo
   real_start=max(0,start_sample);real_end=min(len(waveform),end_sample);segment=waveform[real_start:real_end]
   segment=np.pad(segment,(max(0,-start_sample),max(0,end_sample-len(waveform))))
   assert len(segment)==end_sample-start_sample
   h=model(torch.from_numpy(segment[None]),output_hidden_states=True).hidden_states[6][0].numpy()
   native=(start_sample+199.5+np.arange(len(h))*320)/16000.;target=times[first:stop];high=np.searchsorted(native,target);assert high.min()>0 and high.max()<len(native)
   low=high-1;weight=((target-native[low])/(native[high]-native[low])).astype('f4')
   features[first:stop]=h[low]*(1-weight[:,None])+h[high]*weight[:,None]
   chunks.append(dict(first_frame=first,end_frame=stop,input_start_sample=start_sample,input_end_sample=end_sample,left_zero_padding_samples=max(0,-start_sample),right_zero_padding_samples=max(0,end_sample-len(waveform)),native_tokens=len(h)))
 assert np.isfinite(features).all()
 tmp=dst.with_suffix('.partial.npy');np.save(tmp,features);tmp.replace(dst);np.save(timedst,times)
 r=dict(status='FROZEN_FEATURES_ONLY_NO_TRAINING_OR_RENDER',input=str(wav),input_sha256=source_hash,model_sha256=model_sha,shape=list(features.shape),dtype=str(features.dtype),frame_grid='source video frame timestamps t=i/25; not half-frame shifted',first_center_seconds=float(times[0]),last_center_seconds=float(times[-1]),source_samples_16k=len(waveform),source_duration=len(waveform)/16000,rate_hz=25,layer=6,hidden_dimension=768,encoder='local Chinese wav2vec2 base, 12-layer frozen encoder',waveform_normalize=False,native_frame_stride_samples=320,native_receptive_field_samples=400,native_first_token_center_samples=199.5,interpolation='linear over exact native token center times',context='10s core with 1s real audio halo on each side; each halo is actual adjacent source except zero-padded recording boundaries; transformer context limited to 12s chunk',padding=chunks,finite=True,feature_sha256=sha(dst),times_sha256=sha(timedst),elapsed_seconds=time.time()-started)
 receipt.write_text(json.dumps(r,indent=2),'utf8');print(tag,r['shape'],round(r['elapsed_seconds'],2),'s',flush=True);return r
