"""Pause-aware unit selection for clean PCM only. Do not use on music or noisy source audio."""
from atlas import *
from scipy.spatial.distance import cdist
def rest(wav,sel,audit,atlas,images,descriptor):
    raw=np.frombuffer(sp.check_output(['ffmpeg','-v','error','-i',str(wav),'-vn','-ar','24000','-ac','1','-f','s16le','-']),'<i2')
    if len(raw)!=len(sel)*960:raise RuntimeError('Driver must use a whole number of 25 fps ticks')
    db=20*np.log10(np.maximum(1e-6,np.sqrt(np.mean((raw.reshape(-1,960).astype('f')/32768)**2,1))))
    quiet=np.flatnonzero(db < -40.)
    windows=[span for span in np.split(quiet,np.flatnonzero(np.diff(quiet)>1)+1) if len(span)>=5]
    w=np.zeros(len(sel),'f')
    for frames in windows:
        enter=np.clip((frames-frames[0]+1)/3,0,1) if frames[0]>0 else 1.
        leave=np.clip((frames[-1]-frames+1)/3,0,1) if frames[-1]+1<len(sel) else 1.
        u=np.minimum(enter,leave)
        w[frames]=u*u*(3-2*u)
    spn=atlas['spans'];q=atlas['q'][spn];yp=atlas['yp']
    gap=np.linalg.norm(q[:,13]-q[:,14],axis=1)
    width=np.linalg.norm(q[:,61]-q[:,291],axis=1)
    up=q[:,[61,291],1].mean(1)-q[:,13,1]
    neutral=(gap<.01)&(np.abs(up)<.03)
    midw=np.median(width[neutral])
    desc=descriptor(images); seq=sel.copy()
    for frames in windows:
        start,end=frames[0],frames[-1]+1
        idx=np.arange(max(start-1,0),min(end+1,len(seq)))
        back=[];opts=[]
        for j,i in enumerate(idx):
            if w[i]==0:
                cand=np.array([sel[i]]);loss=np.zeros(1)
            else:
                target=(1-w[i])*gap[sel[i]]+w[i]*.006
                tw=(1-w[i])*width[sel[i]]+w[i]*midw
                loss=((gap-target)/.007)**2+((width-tw)/.027)**2+((yp[spn]-yp[BASE+i])**2).sum(1)/.04**2
                loss+=w[i]*((up/.025)**2)
                if w[i]>.85:loss[gap>.013]+=15.
                cand=np.argpartition(loss,130)[:130]
                if j:
                    cand=np.unique(np.r_[cand,np.clip(last+1,0,len(gap)-1)])
                loss=loss[cand]
            if j:
                dx=cand[None,:]-last[:,None]
                visible=cdist(desc[last],desc[cand],'sqeuclidean')
                penalty=1.4*visible+4.6*((dx<0)|(dx>2))+1.3*(dx==2)+2.8*(dx==0)
                total=prev[:,None]+penalty
                a=total.argmin(0);back.append(a)
                loss=loss+total[a,np.arange(len(cand))]
            opts.append(cand);prev=loss;last=cand
        pos=np.argmin(prev)
        for j in range(len(idx)-1,-1,-1):
            seq[idx[j]]=opts[j][pos]
            if j:pos=back[j-1][pos]
    assert np.all(seq[w==0]==sel[w==0])
    dx=np.diff(seq)
    audit.update(rest_strength=w,pre_rest=spn[sel],rest_changed=seq!=sel,dbfs=db,picked_source=spn[seq],picked_gap=gap[seq],picked_width=width[seq],unit_start=np.r_[True,(dx<0)|(dx>2)])
    audit['sim'][seq!=sel]=np.nan
    if 'visible_chosen' in audit:
        audit['visible_chosen']=np.load('appearance.npz')['metrics'][seq,0]
    return seq,audit
