"""Constrained phonetic unit selection in the same set-up, no test frames used."""
from atlas import *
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
def path(tag,atlas,patches,version):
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
    def dist(p,q,r):
        return np.square((p[:,None]-q[None,:])/r)
    err=dist(target,g,.012)+dist(wt,w,.027)+dist(ct,c,.030)+dist(ht,h,.042)+dist(contact,closure,.65)
    err+=cdist(terrain[BASE:BASE+n]/[.056,.050],terrain[spn]/[.056,.050],'sqeuclidean').astype('f')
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
    t0=np.arange(n);s0=np.arange(len(spn))
    def shifted(k):
        return err[np.clip(t0+k,0,n-1)[:,None],np.clip(s0+k,0,len(spn)-1)]
    score=err+.28*(shifted(-1)+shifted(1))+.085*(shifted(-2)+shifted(2))
    score[:,[0,-1]]+=1.e3
    desc=descriptor(patches)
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
            penalty[delta==0]=2.35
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
                if version=='optical':
                    cost_v=((view[None,now]-view[last,None])-(photo[i]-photo[i-1]))/.033
                    penalty+=.64*np.square(cost_v)
            allcost=cost[:,None]+penalty
            idx=allcost.argmin(axis=0);back.append(idx)
            cost=err[i,now]+allcost[idx,np.arange(len(now))]
        last=now;cs.append(now)
    j=cost.argmin()
    for i in range(n-1,-1,-1):
        best.append(cs[i][j])
        if i:j=back[i-1][j]
    sel=np.array(best[::-1])
    jump=np.diff(sel)
    audit=dict(predicted_gap=gt,goal=target,model_contact=prob,picked_gap=g[sel],picked_width=w[sel],picked_source=spn[sel],sim=phon[np.arange(n),sel],unit_start=np.r_[True,(jump>2)|(jump<0)])
    if version=='optical':
        audit.update(visible_target=photo,visible_chosen=view[sel])
    return sel,audit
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
def focus(tag,version):
    out=HERE/tag/version
    out.mkdir(exist_ok=False)
    started=time.perf_counter()
    atlas=np.load('atlas.npz'); patches=np.load('patches.npy',mmap_mode='r')
    info=json.loads(read('atlas.json'))
    if sha('patches.npy')!=info['atlas_sha'] or sha('atlas.npz')!=info['map_sha']:raise RuntimeError('atlas changed')
    wav=Path(json.loads(read(HERE/tag/(tag+'.json')))['input'])
    if sha(wav)!=json.loads(read(HERE/tag/(tag+'.json')))['input_sha256']:raise RuntimeError('driver changed')
    if version in ('dryvoice','dry-optical'):
        from pauses import rest
        pick,audit=path(tag,atlas,patches,'optical' if version=='dry-optical' else 'calibrated')
        pick,audit=rest(wav,pick,audit,atlas,patches,descriptor)
    else:
        pick,audit=path(tag,atlas,patches,version)
    n=len(pick)
    if n>368:raise ValueError('Insufficient continuous plate')
    pathout=out/'speaker.mp4'
    cmd=['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','bgr24','-s','720x694','-framerate','25','-i','pipe:0','-i',str(wav),'-map','0:v','-map','1:a','-c:v','libx264','-preset','fast','-threads','4','-crf','13','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',str(pathout)]
    base=cv2.VideoCapture(info['base'])
    mm=atlas['M'][BASE:BASE+n]
    alpha,ring=mask()
    yy,xx=np.mgrid[:H,:W]
    grid=np.stack([np.ones_like(xx),(xx-X)/X,(yy-Y)/Y],2).astype('f')
    corr=[];src=[];jumps=[];safety=[]
    for i,j in enumerate(pick):
        ok,frame=base.read()
        assert ok
        tr=cv2.warpAffine(frame,mm[i],(W,H),flags=cv2.INTER_CUBIC)
        src.append(tr);corr.append(aligncolors(patches[j],tr,ring))
    base.release()
    base=cv2.VideoCapture(info['base'])
    enc=sp.Popen(cmd,stdin=sp.PIPE)
    bbox=[];seq=[];masks=[];manual=[]
    for i,j in enumerate(pick):
        ok,frame=base.read();assert ok
        im=patches[j].astype('f')+np.clip(grid@corr[i],-20,20)
        warped=cv2.warpAffine(im,mm[i],(720,694),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_CUBIC)
        blend=cv2.warpAffine(alpha,mm[i],(720,694),flags=cv2.WARP_INVERSE_MAP)
        new=frame.copy()
        valid=blend>0; a=blend[valid,None]
        new[valid]=np.rint((1-a)*frame[valid]+a*warped[valid]).clip(0,255).astype('uint8')
        y,x=np.where(valid);bbox.append([int(x.min()),int(y.min()),int(x.max()),int(y.max())])
        # Direct measurement before H.264.
        delta=cv2.absdiff(new,frame)
        safety.append([int(delta[~valid].max()),int(valid.sum()),float(delta[valid].mean())])
        seq.append(cv2.warpAffine(new,mm[i],(W,H),flags=cv2.INTER_CUBIC))
        masks.append(blend[::2,::2]>.01)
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
    write(out/'render.json',stats)
    print(tag,stats['mouth_units'],stats['original_delta_p50_p95_max'],stats['new_delta_p50_p95_max'],stats['biggest_transitions'],stats['seconds'],flush=True)
    np.savez_compressed(out/'details.npz',source=src,selected=patches[pick],result=seq)
