"""Constrained phonetic unit selection in the same set-up, no test frames used."""
from atlas import *
from jaw import JawTrack, plate_start, refine_chin, patch_origins
from articulation import (release_cues, constrain, aligned_cues, release_edges,
                          replay_cost, opening_edges, photographed_closures, _bands)
from scipy.spatial.distance import cdist
def features(tag,z,spans):
    folder=FEATURE.parent
    ref=json.loads(read(FEATURE.with_suffix('.json')))
    info=json.loads(read(HERE/tag/(tag+'.json')))
    assert ref['model_sha256']==info['model_sha256']
    assert sha(FEATURE)==ref['feature_sha256']
    assert sha(HERE/tag/(tag+'.npy'))==info['feature_sha256']
    sx=np.load(FEATURE)[spans].astype('f')
    tx=np.load(HERE/tag/(tag+'.npy')).astype('f')
    def unit(x):
        x=(x-x.mean(0))@z['basis']
        return x / np.linalg.norm(x,axis=1,keepdims=True).clip(1e-4)
    return unit(tx),unit(sx)

def splice_cost(q, spans, patches):
    """Price only cut/skip edges outside the speaker's recorded motion range.

    Learn the scale on successive real frames. Compare actual lip texture
    and both corners in patch space; PCA and aperture alone miss short
    flashes at a splice. A genuine consecutive pair always costs zero.
    """
    steps = np.flatnonzero(np.diff(spans) == 1)
    if len(steps) < 24:
        return None
    # Center luminance to ignore a smooth change of lighting at a cut.
    detail = np.stack([cv2.resize(cv2.cvtColor(p[38:86,40:152],cv2.COLOR_BGR2GRAY),
                       (28,12), interpolation=cv2.INTER_AREA) for p in patches]).astype('f')
    detail -= detail.mean(axis=(1,2),keepdims=True)
    tex = detail.reshape(len(spans),-1)
    points = q[spans[:,None],[61,291,17]]*200 + patch_origins(q)[spans,None]
    result = np.zeros((len(spans),len(spans)),np.float32)
    for vec in (tex/np.sqrt(tex.shape[1]), points[:,2], points[:,:2].reshape(len(spans),4)):
        vec = vec.astype('f')
        nv = np.sum(vec**2,axis=1)
        diff = np.sqrt(np.maximum(0,(nv[:,None]+nv)-2*(vec@vec.T)))
        lo,hi = np.percentile(diff[steps,steps+1],[75,95])
        if hi > lo+1.e-3:
            result += np.clip((diff-lo)/(hi-lo),0,4)**2
    # A skipped release can go from closed to wide in one tick even when
    # tooth colour hardly changes. Keep natural, uncut releases untouched.
    y = points[:,2,1]
    speed = np.abs(y[:,None] - y[None,:])
    limit = np.percentile(speed[steps,steps+1],95)
    if limit > 1.:
        result += np.minimum(48.,24*np.maximum(0.,speed/limit-1)**2)
    result[steps,steps+1] = 0.
    return result


def descriptor(pics):
    # Dentition, relative brightness and corners at low resolution help avoid pops between units.
    t=np.stack([cv2.resize(cv2.cvtColor(p[28:97,22:170],cv2.COLOR_BGR2GRAY),(16,8),interpolation=cv2.INTER_AREA) for p in pics]).astype('f')
    t-=t.mean((1,2),keepdims=True)
    t=t.reshape(len(t),-1)
    mu,vec=cv2.PCACompute(t,mean=None,maxComponents=18)
    return (t-mu)@vec.T/(np.sqrt(t.shape[1])*7.0)
def params(g):
    return (np.linalg.norm(g[:,13]-g[:,14],axis=1), np.linalg.norm(g[:,61]-g[:,291],axis=1),
            g[:,[61,291],1].mean(1)-g[:,13,1],g[:,17,1]-g[:,0,1])
def steady_vowels(target, cues, aligned):
    # Five ticks at 25 fps. One pixel at a 200 px eye span.
    steady = np.zeros(len(target), bool)
    if aligned and len(target) >= 5:
        window = np.lib.stride_tricks.sliding_window_view
        steady[2:-2] = ((np.ptp(window(target, 5), axis=1) < .005)
                         & ~window(cues, 5).any(1))
    return steady


def guard_head_turn(sel, target, cues, atlas, start, g, extra):
    # An isolated donor cut on a strong sideways head movement can add a
    # second lurch. Extend the previous run by ONE real photograph only
    # if the mouth stays within 1 px of the requested opening, both runs
    # remain intact and the phonetic contact window is entirely clear.
    n=len(sel)
    if n < 8:
        return sel
    spans=atlas['spans']
    q=atlas['q'][start:start+n]
    rigid=patch_origins(q)+200*q[:,[2,6,33,263]].mean(1)
    inv=np.stack([cv2.invertAffineTransform(m) for m in atlas['M'][start:start+n]])
    x=(inv[:,0,:2]*rigid).sum(1)+inv[:,0,2]
    step=np.r_[0.,np.abs(np.diff(x))]
    limit=max(1.,3.*np.median(np.linalg.norm(inv[:,:,0],axis=1)),np.percentile(step,95))
    use=sel.copy()
    for i in np.flatnonzero(step > limit):
        if i < 4 or i+3 >= n or cues[i-4:i+4].any() or step[i+1] >= limit:
            continue
        delta=np.diff(spans[use[i-4:i+4]])
        if 0 <= delta[3] <= 2 or np.count_nonzero(delta!=1)!=1:
            continue
        j=use[i-1]+1
        if j >= len(g) or spans[j] != spans[use[i-1]]+1:
            continue
        if np.any(use[max(0,i-12):i+13]==j) or abs(g[j]-target[i]) > .005:
            continue
        if extra[j,use[i+1]] <= extra[use[i-1],use[i]]+1.:
            use[i]=j
    return use


def skin_budget(lip_y, filmed, selected, cues):
    # The skin fit removes slow pose differences before applying its travel
    # limit. Estimate that same demand here; a single stroke is not a run.
    from scipy.ndimage import gaussian_filter1d
    chosen=lip_y[selected]
    bias=gaussian_filter1d(chosen-filmed,10.)
    excursion=.9*(gaussian_filter1d(chosen,.45)-filmed-bias)
    high=(abs(excursion)>9.) & (cues==0)
    span=high & (np.r_[False,high[:-1]] | np.r_[high[1:],False])
    if not span.any():
        return None
    need=.9*abs(lip_y[None,:]-(filmed+bias)[:,None])
    risk=np.maximum(0.,need-8.)
    # Compare a small neighbourhood so that the overload cannot simply
    # move to a neighbouring frame. A photographed closure still wins.
    near=np.convolve(span.astype(float),np.ones(3),mode='full')[1:-1]>0
    near &= cues==0
    return near[:,None]*np.minimum(65.,15*risk**2)


def path(tag,atlas,patches,version,start=BASE):
    if version not in ('v1','v2','calibrated','optical'):raise ValueError(version)
    spn=atlas['spans']
    d=np.load(HERE/tag/'speech.npz')
    ids=d['ids'];t=d['shape'].reshape(-1,len(ids),2)
    n=len(t);geo=np.zeros((n,468,2),'f');geo[:,ids]=t
    data=atlas['q'][spn]; terrain=atlas['yp']
    gt,wt,ct,ht=params(geo);g,w,c,h=params(data)
    prob=d['closed_probability'];cut=float(d['closed_cut'])
    # Boost high confidence contact. Keep the original uncertainty near the decision boundary.
    target=np.maximum(.003,gt-.006*np.clip((prob-cut)/(1-cut),0,1))
    contact=np.clip((prob-.08)/.64,0,1)
    closure=np.clip((.022-g)/.012,0,1)
    state=np.load(TRAINED/'normalization.npz')
    a,b=features(tag,state,spn)
    phon=a@b.T
    if version in ('calibrated','optical'):
        # Undo regression toward the mean using only the later appearance library.
        # Do not refit any weights or use any comparison episode's true mouth.
        lut=np.load(LIB/'camera.npz')
        target=np.interp(gt,lut['prediction'],lut['actual']).astype('f')
        contact=np.clip((prob-float(lut['low']))/(max(1.e-7,float(lut['high'])-float(lut['low']))),0,1)
    cues=np.zeros(n,'f')
    aligned=False
    eligible=None
    can_close=bool(np.quantile(g,.045)<.016)
    if version=='calibrated' and can_close:
        driver=Path(json.loads(read(HERE/tag/(tag+'.json')))['input'])
        timing=HERE/'timing.json'
        if timing.exists():
            record=json.loads(read(timing))
            if record['sha256']!=sha(HERE/'voice.wav'):
                raise ValueError('逐字时间与当前配音不匹配。')
            cues=aligned_cues(driver,prob,record['marks'])
            aligned=True
        else:
            cues=release_cues(driver,prob,cut)
        target,contact=constrain(target,contact,g,cues)
    def dist(p,q,r):
        return np.square((p[:,None]-q[None,:])/r)
    err=dist(target,g,.012)+dist(wt,w,.027)+dist(ct,c,.030)+dist(ht,h,.042)+dist(contact,closure,.65)
    err+=cdist(terrain[start:start+n]/[.056,.050],terrain[spn]/[.056,.050],'sqeuclidean').astype('f')
    err+=5.8*(1-phon)
    if version!='v1':
        # A donor can have the right geometric gap but the wrong visibility of the incisors.
        # Penalize implausible tooth texture at predicted contact, and large deviations from
        # the shape model, including the lower lip and the horizontal spread of the mouth.
        z=patches[:,45:78,64:128,:].astype('f')
        b0,g0,r0=z.transpose(3,0,1,2)
        teeth=np.mean(np.clip((g0-r0+39)/20,0,1)*np.clip((g0-81)/38,0,1)*np.clip((b0-58)/38,0,1),axis=(1,2))
        err+=dist(target,g,.011)+dist(wt,w,.022)
        err+=np.square(contact[:,None]*teeth[None,:]/.039)
        # A real contraction can be missed even with a small landmark
        # error. Prefer a photographed seal to an exposed incisor row.
        if version=='calibrated':
            err+=cues[:,None]**2 * (np.clip((g[None,:]-.011)/.01,0,2)**2 * 4
                                     + np.clip(teeth[None,:]/.019,0,3)**2)
            # Frame transitions must not extend the stop into the next
            # vowel when geometry and the contact head both say open.
            opening=np.clip((target-.017)/.011,0,1)*(1-contact)
            err+=2.5*opening[:,None]*np.clip((.020-g[None,:])/.008,0,1)
            if aligned and np.any(cues==1):
                eligible=photographed_closures(patches,g,teeth)
                if eligible is not None:
                    err[np.ix_(cues==1,~eligible)]+=90.
    if version=='optical':
        # Reread lip visibility in donor photographs before committing to a unit.
        # Preserve the original audio model, raw predictions and camera prior.
        high=np.load(HERE/'appearance.npz')
        assert np.array_equal(high['spans'],spn) and str(high['video'])==json.loads(read('atlas.json'))['sha']
        view=high['metrics'][:,0].astype('f')
        assert np.all(np.isfinite(view))
        level=np.linspace(.005,.995,100)
        photo=np.interp(target,np.quantile(g,level),np.quantile(view,level)).astype('f')
        # The visual estimate and the separate acoustic contact head must agree
        # on a closure. Preserve ambiguity for intermediate probabilities.
        photo=np.maximum(photo,.044*np.clip((.80-prob)/.48,0,1))
        err+=dist(photo,view,.019)
        err+=4.0*np.square(np.clip((.57-prob[:,None])/.42,0,1))*np.clip((.039-view[None,:])/.025,0,1)
    if version=='calibrated' and np.any(cues==1):
        # Keep the attack on the audio clock. A protected bilabial must
        # not borrow another frame from a clearly open following vowel.
        release=np.r_[False,cues[:-1]==1] & (cues==0)
        closed=np.quantile(g,.045)
        need=np.minimum(.72*target[:,None],closed+.015)-g[None,:]
        err+=release[:,None]*24*np.clip(need/.009,0,1)**2
    join=release_edges(cues)
    phase=opening_edges(_bands(driver,n)[0],cues) if np.any(cues>.8) else np.zeros(n,bool)
    extra=splice_cost(atlas['q'],spn,patches) if version=='calibrated' else None
    if extra is not None:
        lip_y = data[:,17,1]*200+patch_origins(atlas['q'])[spn,1]
        natural = np.percentile(abs(np.diff(lip_y,2)),95)
        # An abrupt opening on the filmed plate already uses most of the
        # available skin travel. Prefer an uncut donor through that stroke.
        base_y=atlas['q'][start:start+n,17,1]*200
        limit=max(1.,np.percentile(abs(np.diff(lip_y)),95))
        travel=np.r_[0.,abs(np.diff(base_y))]
        clash=np.minimum(32.,16*np.maximum(0.,travel/limit-1)**2)
        # A short steady vowel gives no support for a rapid open/close
        # reversal. Never flatten a requested closure or release.
        steady=steady_vowels(target,cues,aligned)
    desc=descriptor(patches)
    def choose(err):
        t0=np.arange(n);s0=np.arange(len(spn))
        def shifted(k):
            return err[np.clip(t0+k,0,n-1)[:,None],np.clip(s0+k,0,len(spn)-1)]
        score=err+.28*(shifted(-1)+shifted(1))+.085*(shifted(-2)+shifted(2))
        score[:,[0,-1]]+=1.e3
        top=126
        ranked=np.argpartition(score,top,axis=1)[:,:top].astype('i')
        best=[];back=[];cs=[]
        for i in range(n):
            nxt=ranked[min(n-1,i+1),:56]-1
            more=last[np.argpartition(cost,72)[:72]]+1 if i else np.empty(0,'i')
            now=np.unique(np.r_[ranked[i],nxt,more].clip(1,len(spn)-2))
            if i==0:
                cost=err[0,now].astype(float)
            else:
                # Assess transitions against the natural continuation as well as the previous frame.
                vis=cdist(desc[last],desc[now],'sqeuclidean')
                go=cdist(desc[last+1],desc[now],'sqeuclidean')
                smooth=.47*vis+.23*go
                penalty=4.85+smooth + .4*np.square((w[last,None]-w[None,now])/.028)
                delta=now[None,:]-last[:,None]
                penalty[delta==1]=0
                penalty[delta==2]=1.15+.27*vis[delta==2]
                penalty[delta==0]=4.0
                if version!='v1':
                    # Match the change of shape, not just the frame. Discontinuities with
                    # a jump in tooth visibility get the biggest cost at steady aperture.
                    dt=target[i]-target[i-1]
                    dw=wt[i]-wt[i-1]
                    change=np.square(((g[None,now]-g[last,None])-dt)/.016)
                    change+=np.square(((w[None,now]-w[last,None])-dw)/.020)
                    sparkle=np.square((teeth[None,now]-teeth[last,None])/(.061+1.6*abs(dt)))
                    shortcut=(delta<0)|(delta>2)
                    penalty+=change+.48*sparkle+.25*vis
                    penalty+=shortcut*(.63*vis+1.45*sparkle+.8*change)
                    # Prefer the real closure-to-vowel motion over cutting in a
                    # single closed frame. Keep a finite escape cost for a poor fit.
                    if join[i]:
                        penalty+=join[i]*(16*shortcut+4*(delta==0)+2*(delta==2))
                    if version=='optical':
                        cost_v=((view[None,now]-view[last,None])-(photo[i]-photo[i-1]))/.033
                        penalty+=.64*np.square(cost_v)
                if version=='calibrated':
                    if phase[i]:
                        # A visually similar closure may be moving in reverse.
                        # Favor a real release without imposing a wider aperture.
                        penalty+=np.square(np.clip((g[last,None]-g[None,now])/.003,0,4))
                    if extra is not None:
                        penalty+=extra[last[:,None],now]
                        penalty+=clash[i]*(delta!=1)
                        # Two skips can turn a genuine five-frame closure into
                        # a three-frame flash. Follow each path's actual parent.
                        if i>=2 and natural>1.:
                            parent=cs[-2][back[-1]]
                            accel=abs(lip_y[parent,None]-2*lip_y[last,None]+lip_y[None,now])
                            uncut=((last-parent)[:,None]==1)&(delta==1)
                            penalty+=np.minimum(32.,18*np.maximum(0.,accel/natural-1)**2)*(~uncut)
                            if steady[i-1]:
                                penalty+=np.minimum(16.,np.maximum(0.,accel-natural*.5)**2)
                            skip=(last-parent)[:,None]==2
                            penalty+=(24. if cues[i-1]==1 else 8.)*skip*(delta==2)
                            if cues[i-1]==1:
                                penalty+=16*skip*shortcut
                    penalty+=replay_cost(cs,back,now)
                allcost=cost[:,None]+penalty
                idx=allcost.argmin(axis=0);back.append(idx)
                cost=err[i,now]+allcost[idx,np.arange(len(now))]
            last=now;cs.append(now)
        j=cost.argmin()
        for i in range(n-1,-1,-1):
            best.append(cs[i][j])
            if i:j=back[i-1][j]
        return np.array(best[::-1])

    sel=choose(err)
    # Only word alignment protects the intended consonants during a
    # second search. An audio-only guess may be a neighbouring syllable.
    if extra is not None and aligned:
        filmed=base_y+patch_origins(atlas['q'])[start:start+n,1]
        cost=skin_budget(lip_y,filmed,sel,cues)
        if cost is not None:
            # One bounded re-selection. Reuse features, photos and timing.
            sel=choose(err+cost.astype(err.dtype))
        sel=guard_head_turn(sel,target,cues,atlas,start,g,extra)
    jump=np.diff(sel)
    audit=dict(predicted_gap=gt,goal=target,model_contact=prob,picked_gap=g[sel],picked_width=w[sel],picked_source=spn[sel],sim=phon[np.arange(n),sel],unit_start=np.r_[True,(jump>2)|(jump<0)])
    audit.update(release_cues=cues, timing_mode=('insufficient' if not can_close
                                               else 'fa-zh' if aligned else 'audio'))
    if extra is not None:
        audit['_splice_cost']=extra
    if eligible is not None:
        audit['closure_pool']=eligible
    if version=='optical':
        audit.update(visible_target=photo,visible_chosen=view[sel])
    return sel,audit
def register_splices(photos, units, cues, rest):
    # A one-pixel horizontal registration error on the first photo of a new
    # unit can look like a left/right twitch. A rigid correction is eligible
    # only for isolated cuts. Both neighbours must independently agree;
    # protect lip closures, genuine consecutive motion and quiet holds.
    n=len(photos)
    shift=np.zeros(n,dtype=np.int8)
    for i in np.flatnonzero(units):
        if i<3 or i+3>=n or np.count_nonzero(units[i-2:i+4])!=1:
            continue
        if np.any(cues[i-2:i+3]) or np.any(rest[i-2:i+3]):
            continue
        a,m,b=[cv2.cvtColor(p,cv2.COLOR_BGR2GRAY).astype('f') for p in photos[i-1:i+2]]
        def agrees(dx,y0,y1,x0,x1,improvement):
            original=m[y0:y1,x0:x1]
            moved=m[y0:y1,x0-dx:x1-dx]
            for side in (a,b):
                target=side[y0:y1,x0:x1]
                if np.mean(abs(moved-target)) >= (1.-improvement)*np.mean(abs(original-target)):
                    return False
            return True
        for dx in (-1,1):
            if (agrees(dx,57,91,60,132,.10) and agrees(dx,36,92,37,155,.03)
                    and agrees(dx,39,57,65,129,.0)):
                shift[i]=dx
                break
    return shift


def mask():
    yy,xx=np.ogrid[:H,:W]
    # Superellipse includes the lip corners but leaves nose, jaw line and head silhouette untouched.
    u=(xx-X)/79
    v=(yy-Y-4)/43
    r=(np.abs(u)**2.45+np.abs(v)**2.45)**(1/2.45)
    ramp=np.clip((1.065-r)/.36,0,1)
    return (ramp*ramp*(3-2*ramp)).astype('f'),((r>.86)&(r<1.10))
def aligncolors(a,b,ring):
    dif=b.astype('f')-a.astype('f')
    # Interpolate only cheek-level illumination from the rim, robust to the lip corners.
    y,x=np.where(ring)
    dif=dif[ring]; grid=np.stack([np.ones_like(x), (x-X)/X,(y-Y)/Y],1)
    dif=np.clip(dif,np.median(dif,0)-9,np.median(dif,0)+9)
    model=np.linalg.lstsq(grid,dif,rcond=None)[0].astype('f')
    return model
def _plate(path, start=0):
    cap=cv2.VideoCapture(path)
    for _ in range(start):
        if not cap.grab():
            cap.release()
            raise ValueError('出镜录像长度不足。')
    return cap


def _plate_offset(atlas,path,n):
    if n==368:
        return 0
    probe=JawTrack(atlas['q'],BASE,np.arange(BASE,BASE+368))
    cap=_plate(path)
    try:
        for matrix in atlas['M'][BASE:BASE+368]:
            ok,frame=cap.read()
            if not ok:
                raise ValueError('出镜录像解码不完整。')
            probe.observe(frame,matrix,retry=True)
    finally:
        cap.release()
    return plate_start(probe.vel,probe.valid,n)


def portrait_alpha(region):
    distance=cv2.distanceTransform((~region).astype('uint8'),cv2.DIST_L2,cv2.DIST_MASK_PRECISE)
    feather=np.clip((distance-4)/18,0,1)
    return np.rint(255*(1-feather*feather*(3-2*feather))).astype('uint8')


def focus(tag,version):
    out=HERE/tag/version
    out.mkdir(exist_ok=False)
    started=time.perf_counter()
    atlas=np.load('atlas.npz'); patches=np.load('patches.npy',mmap_mode='r')
    info=json.loads(read('atlas.json'))
    if sha('patches.npy')!=info['atlas_sha'] or sha('atlas.npz')!=info['map_sha']:raise RuntimeError('atlas changed')
    wav=Path(json.loads(read(HERE/tag/(tag+'.json')))['input'])
    if sha(wav)!=json.loads(read(HERE/tag/(tag+'.json')))['input_sha256']:raise RuntimeError('driver changed')
    used=np.r_[BASE:BASE+368,atlas['spans']]
    if not all(np.isfinite(atlas[k][used]).all() for k in ('M','q','yp')):
        raise ValueError('人物定位数据不完整，请重新创建人物。')
    with np.load(HERE/tag/'speech.npz') as speech:
        n=len(speech['shape'])
    if n>368:raise ValueError('Insufficient continuous plate')
    # The lip and pause searches must use the pose that will actually be shown.
    slide=_plate_offset(atlas,info['base'],n) if version=='dryvoice' else 0
    start=BASE+slide
    if version in ('dryvoice','dry-optical'):
        from pauses import rest
        pick,audit=path(tag,atlas,patches,'optical' if version=='dry-optical' else 'calibrated',start)
        camera=LIB.parents[1]/'camera.mp4'
        if not info.get('sha') or not camera.is_file():
            camera=None
        elif sha(camera)!=info['sha']:
            raise ValueError('出镜原片已变更，请核对人物档案。')
        pick,audit=rest(wav,pick,audit,atlas,patches,descriptor,camera,start)
    else:
        pick,audit=path(tag,atlas,patches,version)
    if len(pick)!=n:raise ValueError('口型帧数与驱动不一致。')
    audit.update(slide=slide)
    pathout=out/'speaker.mp4'
    cmd=['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','bgr24','-s','720x694','-framerate','25','-i','pipe:0','-i',str(wav),'-map','0:v','-map','1:a','-c:v','libx264','-preset','fast','-threads','4','-crf','13','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',str(pathout)]
    base=_plate(info['base'],slide)
    mm=atlas['M'][start:start+n]
    alpha,ring=mask()
    yy,xx=np.mgrid[:H,:W]
    grid=np.stack([np.ones_like(xx),(xx-X)/X,(yy-Y)/Y],2).astype('f')
    corr=[];src=[];jumps=[];safety=[]
    jaw=JawTrack(atlas['q'],start,audit['picked_source'],coupled=version=='dryvoice')
    for i,j in enumerate(pick):
        ok,frame=base.read()
        assert ok
        jaw.observe(frame,mm[i],retry=version=='dryvoice')
        tr=cv2.warpAffine(frame,mm[i],(W,H),flags=cv2.INTER_CUBIC)
        src.append(tr);corr.append(aligncolors(patches[j],tr,ring))
    base.release()
    samples=(src,patches[pick]) if version=='dryvoice' else (None,None)
    audit.update(jaw.solve(*samples))
    if version=='dryvoice':
        audit['lip_x']=register_splices(samples[1],audit['unit_start'],
                                        audit['release_cues'],audit['rest_strength'])
        base=_plate(info['base'],slide)
        try:
            shift=patch_origins(atlas['q'])[start:start+n]
            jaw.fine=refine_chin(jaw,mm,atlas['q'][start:start+n],shift,base)
            audit['jaw_fine']=jaw.fine
        finally:
            base.release()
    base=_plate(info['base'],slide)
    enc=sp.Popen(cmd,stdin=sp.PIPE)
    bbox=[];seq=[];masks=[];manual=[]
    portrait_region=np.zeros((694,720),dtype=bool) if version=='dryvoice' else None
    for i,j in enumerate(pick):
        ok,frame=base.read();assert ok
        im=patches[j].astype('f')+np.clip(grid@corr[i],-20,20)
        # Keep the original camera, feather, jaw and RGB geometry. Use the
        # existing inverse sample only once; no second interpolation pass.
        donor=mm[i].copy()
        if version=='dryvoice':
            donor[0,2] -= audit['lip_x'][i]
        warped=cv2.warpAffine(im,donor,(720,694),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_CUBIC)
        blend=cv2.warpAffine(alpha,mm[i],(720,694),flags=cv2.WARP_INVERSE_MAP)
        new,jaw_region=jaw.apply(frame,mm[i],i)
        valid=blend>0; a=blend[valid,None]
        new[valid]=np.rint((1-a)*new[valid]+a*warped[valid]).clip(0,255).astype('uint8')
        y,x=np.where(valid);bbox.append([int(x.min()),int(y.min()),int(x.max()),int(y.max())])
        valid |= jaw_region
        if portrait_region is not None:
            portrait_region |= valid
        # Direct measurement before H.264.
        delta=cv2.absdiff(new,frame)
        safety.append([int(delta[~valid].max()),int(valid.sum()),float(delta[valid].mean())])
        seq.append(cv2.warpAffine(new,mm[i],(W,H),flags=cv2.INTER_CUBIC))
        masks.append(valid[::2,::2])
        enc.stdin.write(new.tobytes())
    enc.stdin.close()
    if enc.wait()!=0:raise RuntimeError('encoder failed')
    base.release()
    np.savez_compressed(out/'timeline.npz',**audit,frame=np.arange(n),sample=np.arange(n)*960,mouth_bbox=bbox,untouched=safety,mask=masks)
    def drift(ary):
        x=np.stack(ary)[:,32:92,30:163,:].astype('f')
        return np.mean(abs(np.diff(x,axis=0)),axis=(1,2,3))
    prev=drift(src);cur=drift(seq)
    js=np.flatnonzero(audit['unit_start'])[1:]
    stats=dict(tag=tag,version=version,frames=n,driver=str(wav),sha_driver=sha(wav),output=sha(pathout),base_sha=sha(info['base']),speech_sha=sha(HERE/tag/'speech.npz'),renderer_sha=sha(__file__),atlas_sha=info['atlas_sha'],fit_sha=sha(TRAINED/'model.pt'),normalization_sha=sha(TRAINED/'normalization.npz'),mouth_units=int(len(js)+1),original_delta_p50_p95_max=np.percentile(prev,[50,95,100]).tolist(),new_delta_p50_p95_max=np.percentile(cur,[50,95,100]).tolist(),switch_delta_p50_p95_max=np.percentile(cur[js-1],[50,95,100]).tolist() if len(js) else [],biggest_transitions=(np.argsort(-cur)[:12]+1).tolist(),max_diff_outside_before_encode=int(np.max(safety,0)[0]),max_modified_percent=float(np.max(safety,0)[1]/(720*694)*100),seconds=time.perf_counter()-started,command=cmd)
    if version in ('dryvoice','dry-optical'):
        stats.update(rest_code_sha=sha(Path(__file__).with_name('pauses.py')),changed_frames=int(audit['rest_changed'].sum()))
    if version not in ('v1','v2'): stats['camera']=sha('camera.npz')
    if version in ('optical','dry-optical'): stats['appearance']=sha('appearance.npz')
    stats.update(plate_start=start,plate_end=start+n,timing_mode=audit['timing_mode'],
                 jaw_sha=sha(Path(__file__).with_name('jaw.py')),jaw_valid_frames=int(sum(jaw.valid)),
                 safety_region='lip and bounded sublabial/chin correction')
    stats.update(articulation_sha=sha(Path(__file__).with_name('articulation.py')),
                 acoustic_cues=int(np.count_nonzero(audit['release_cues'])))
    if portrait_region is not None:
        # One matte for the take protects the edited pixels and keeps the feather stationary.
        matte=out/'portrait-mask.pgm'
        matte.write_bytes(b'P5\n720 694\n255\n'+portrait_alpha(portrait_region).tobytes())
        stats['portrait_mask_sha256']=sha(matte)
    write(out/'render.json',stats)
    print(tag,stats['mouth_units'],stats['original_delta_p50_p95_max'],stats['new_delta_p50_p95_max'],stats['biggest_transitions'],stats['seconds'],flush=True)
    np.savez_compressed(out/'details.npz',source=src,selected=patches[pick],result=seq)
