"""Pause-aware unit selection for clean PCM only. Do not use on music or noisy source audio."""
from atlas import *
from articulation import initial_hold, pause_contact_cost, replay_cost
from scipy.spatial.distance import cdist

# Context outside a pause includes the first frame of the older pair.
REPLAY_CONTEXT = 13

def recorded_rest(samples, spans, pool):
    """Prefer natural silence over a narrow vowel with a similar lip gap."""
    n=len(samples)//960
    if not len(spans) or n<=spans[-1]:
        return None
    levels=samples[:n*960].reshape(n,960).astype('f')/32768
    quiet=pool & (np.mean(levels[spans]**2,axis=1)<1e-4)
    if np.any(quiet[:-2]&quiet[1:-1]&quiet[2:]):
        return quiet
    return None


def rest(wav,sel,audit,atlas,images,descriptor,source=None,plate_start=BASE):
    raw=np.frombuffer(sp.check_output(['ffmpeg','-v','error','-i',str(wav),'-vn','-ar','24000','-ac','1','-f','s16le','-']),'<i2')
    if len(raw)!=len(sel)*960:raise RuntimeError('Driver must use a whole number of 25 fps ticks')
    db=20*np.log10(np.maximum(1e-6,np.sqrt(np.mean((raw.reshape(-1,960).astype('f')/32768)**2,1))))
    quiet=np.flatnonzero(db < -40.)
    windows=[span for span in np.split(quiet,np.flatnonzero(np.diff(quiet)>1)+1) if len(span)>=5]
    hold=0
    if windows and windows[0][0]==0:
        hold=initial_hold(db,audit['release_cues'],len(windows[0]))
        if hold:
            windows[0]=np.arange(hold)
    w=np.zeros(len(sel),'f')
    for frames in windows:
        enter=np.clip((frames-frames[0]+1)/3,0,1) if frames[0]>0 else 1.
        leave=np.clip((frames[-1]-frames+1)/3,0,1) if frames[-1]+1<len(sel) else 1.
        u=1. if hold and frames[0]==0 else np.minimum(enter,leave)
        w[frames]=u*u*(3-2*u)
    spn=atlas['spans'];q=atlas['q'][spn];yp=atlas['yp']
    gap=np.linalg.norm(q[:,13]-q[:,14],axis=1)
    width=np.linalg.norm(q[:,61]-q[:,291],axis=1)
    up=q[:,[61,291],1].mean(1)-q[:,13,1]
    neutral=(gap<.01)&(np.abs(up)<.03)
    # An empty neutral set used to propagate NaN through the entire pause.
    if not neutral.any():
        neutral=gap<=np.quantile(gap,.05)
    midw=np.median(width[neutral])
    desc=descriptor(images); seq=sel.copy()
    extra=audit.pop('_splice_cost',None)
    pool=audit.pop('closure_pool',None)
    quiet_pool=None
    if source is not None and pool is not None and windows:
        pcm=sp.check_output(['ffmpeg','-v','error','-nostdin','-i',str(source),'-vn',
                             '-af','aresample=24000:first_pts=0','-ac','1','-f','s16le','-'])
        quiet_pool=recorded_rest(np.frombuffer(pcm,'<i2'),spn,pool)
    audit['quiet_candidates']=0 if quiet_pool is None else int(quiet_pool.sum())
    cut_cost=4.6
    fixed=w==0
    for frames in windows:
        protected=pool is not None and np.any(audit['release_cues'][frames]==1)
        start,end=frames[0],frames[-1]+1
        idx=np.arange(max(start-REPLAY_CONTEXT,0),min(end+1,len(seq)))
        back=[];opts=[]
        for j,i in enumerate(idx):
            if i<start or fixed[i]:
                # Earlier pauses may already have changed these frames.
                cand=seq[i:i+1].copy();loss=np.zeros(1)
            else:
                target=(1-w[i])*gap[sel[i]]+w[i]*.006
                tw=(1-w[i])*width[sel[i]]+w[i]*midw
                loss=((gap-target)/.007)**2+((width-tw)/.027)**2+((yp[spn]-yp[plate_start+i])**2).sum(1)/.04**2
                loss+=w[i]*((up/.025)**2)
                if w[i]>.85:loss[gap>.013]+=15.
                if protected:
                    if quiet_pool is not None:
                        loss[~quiet_pool]+=cut_cost*w[i]
                    pause_contact_cost(loss,pool,audit['release_cues'][i],w[i],cut_cost)
                cand=np.argpartition(loss,130)[:130]
                if j:
                    cand=np.unique(np.r_[cand,np.clip(last+1,0,len(gap)-1)])
                loss=loss[cand]
                # The first fixed frame is scored in the search below. Score
                # the rest of its fixed continuation before paths converge.
                following = seq[end+1:i+5][fixed[end+1:i+5]]
                loss += 24 * (cand[:,None] == following).sum(axis=1)
            if j:
                dx=cand[None,:]-last[:,None]
                visible=cdist(desc[last],desc[cand],'sqeuclidean')
                penalty=1.4*visible+cut_cost*((dx<0)|(dx>2))+1.3*(dx==2)+2.8*(dx==0)
                if extra is not None:
                    penalty+=extra[last[:,None],cand]
                if i>=start:
                    # A fixed horizon alone lets a longer quiet take loop.
                    # Remember each path back to the entrance of this pause.
                    penalty+=replay_cost(opts,back,cand,lookback=max(REPLAY_CONTEXT-1,i-start))
                    # Match the same pair rule against fixed speech ahead.
                    # A later pause will check against this one when it runs.
                    lo, hi = max(end+1,i+5), min(len(seq),i+REPLAY_CONTEXT)
                    if lo < hi:
                        pairs = fixed[lo-1:hi-1] & fixed[lo:hi]
                        for before, after in zip(seq[lo-1:hi-1][pairs], seq[lo:hi][pairs]):
                            penalty += 18 * ((last[:,None] == before) & (cand[None,:] == after))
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
