"""Train Sunny's subject-specific Mandarin speech to lip-and-jaw geometry on episode-disjoint data."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
import numpy as np
import torch
from torch import nn

ROOT=Path(__file__).resolve().parent
SSL=ROOT.parent/'acoustic/chinese-ssl'
CORPUS=ROOT.parent/'motion-corpus'
IDS=np.array([61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146,78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95,172,136,150,149,176,148,152,377,400,378,379,365,397,57,287,18,200],dtype=np.int32)
FOLDS=['training']
VAL='validation'
TEST=()
RANK=80
LAGS=(-3,-1,0,1,3)
THRESHOLD=.016
SEED=23463
FPS=25

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def save_json(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),'utf8')
def target_geometry(record):
    pts=record['landmarks'].astype('f')*np.array([int(record['width']),int(record['height'])],'f')
    eye=pts[:,263]-pts[:,33]
    scale=np.maximum(.001,np.linalg.norm(eye,axis=1))
    ex=eye/scale[:,None]; ey=np.stack([-ex[:,1],ex[:,0]],axis=1)
    rel=(pts[:,IDS]-pts[:,2:3])/scale[:,None,None]
    y=np.stack([np.einsum('nki,ni->nk',rel,ex),np.einsum('nki,ni->nk',rel,ey)],axis=-1)
    return y.reshape(len(y),-1)
def aperture(y):
    a=int(np.flatnonzero(IDS==13)[0])*2
    b=int(np.flatnonzero(IDS==14)[0])*2
    return np.linalg.norm(y[:,a:a+2]-y[:,b:b+2],axis=1)
def source(tag):
    geo=np.load(CORPUS/(tag+'.npz'))
    xy=target_geometry(geo)
    mask=geo['valid'].copy() & np.isfinite(xy).all(1)

    feat=np.load(SSL/(tag+'.npy')).astype('f')
    if len(feat)!=len(mask):raise ValueError((tag,len(feat),len(mask)))
    return feat,xy,mask
def design(x,center,basis):
    f=(x-center)@basis
    idx=np.arange(len(f))
    return np.concatenate([f[np.clip(idx+lag,0,len(f)-1)] for lag in LAGS],axis=1)
class ShapeNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.body=nn.Sequential(nn.Linear(RANK*len(LAGS),256),nn.LayerNorm(256),nn.SiLU(),nn.Dropout(.12),nn.Linear(256,144),nn.SiLU())
        self.shape=nn.Linear(144,2*len(IDS))
        self.contact=nn.Linear(144,1)
        self.gap=nn.Linear(144,1)
    def forward(self,x):
        x=self.body(x)
        return self.shape(x),self.contact(x).squeeze(-1),self.gap(x).squeeze(-1)
def score(y,p,prob,cut):
    real=aperture(y)
    g=aperture(p)
    def metrics(obs,pred):
        tp=int((obs&pred).sum());fp=int((~obs&pred).sum());fn=int((obs&~pred).sum())
        return dict(positive=int(obs.sum()),predicted=int(pred.sum()),precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),f1=2*tp/max(1,2*tp+fp+fn))
    return dict(frames=len(y),gap_correlation=float(np.corrcoef(real,g)[0,1]),gap_mae=float(np.abs(real-g).mean()),
                probability_closure=metrics(real<=THRESHOLD,prob>=cut),geometry_closure=metrics(real<=THRESHOLD,g<=THRESHOLD))
def run(st,features):
    net,center,basis,mu,sd=st
    d=design(features,center,basis)
    with torch.inference_mode():
        y,prob,gap=net(torch.from_numpy(d))
    coords=y.numpy()*sd+mu
    # The separate nonnegative aperture head prevents the full vector loss from averaging away lip contact.
    # Move the central points along their existing direction, keeping their centre and the rest of the mesh.
    q=coords.reshape(len(coords),-1,2); a=list(IDS).index(13); b=list(IDS).index(14)
    v=q[:,b]-q[:,a];norm=np.linalg.norm(v,axis=1,keepdims=True).clip(.0001); mid=(q[:,a]+q[:,b])/2
    target=(gap.numpy()*.025+.032).clip(0,.16)[:,None]
    q[:,a]=mid-.5*v/norm*target
    q[:,b]=mid+.5*v/norm*target
    return coords,prob.sigmoid().numpy()
def train():
    if (ROOT/'model.pt').exists():raise FileExistsError('Use predict on the recorded model; do not overwrite it')
    torch.manual_seed(SEED);rng=np.random.default_rng(SEED);torch.set_num_threads(4)
    samples=[]
    for tag in FOLDS:
        x,y,m=source(tag); samples.append(x[rng.choice(np.flatnonzero(m),min(700,int(m.sum())),replace=False)])
    anchors=np.concatenate(samples);center=anchors.mean(0)
    _,ev=np.linalg.eigh(np.cov((anchors-center).T))
    basis=ev[:,-RANK:].astype('f')
    s=((anchors-center)@basis).std(0).clip(.03)
    basis/=s
    xlist=[];ylist=[];counts={}
    for tag in FOLDS:
        x,y,m=source(tag)
        xlist.append(design(x,center,basis)[m]);ylist.append(y[m]);counts[tag]=int(m.sum())
    X=torch.from_numpy(np.concatenate(xlist)); Y=np.concatenate(ylist)
    mu=Y.mean(0);sd=Y.std(0).clip(.015);T=torch.from_numpy((Y-mu)/sd)
    gaps=aperture(Y);closed=torch.from_numpy((gaps<=THRESHOLD).astype('f'));gt=torch.from_numpy((gaps-.032)/.025)
    if closed.mean() in (0.,1.):raise ValueError("请换一条有开合口和停顿的正脸录像")
    xpos=torch.tensor(float((1-closed.mean())/closed.mean()))
    vx,vy,vm=source(VAL)
    net=ShapeNet();opt=torch.optim.AdamW(net.parameters(),lr=.00065,weight_decay=.002)
    state=(net,center,basis,mu,sd);best=float('inf');history=[]
    # Fixed epochs and selection episode; no test data or external QA participates.
    for epoch in range(1,25):
        net.train()
        for idx in torch.randperm(len(X)).split(512):
            yp,lg,gp=net(X[idx])
            loss=nn.functional.smooth_l1_loss(yp,T[idx])+nn.functional.smooth_l1_loss(gp,gt[idx])+.6*nn.functional.binary_cross_entropy_with_logits(lg,closed[idx],pos_weight=xpos)
            opt.zero_grad();loss.backward();opt.step()
        net.eval(); pred,pr=run(state,vx)
        cut=max(np.arange(.25,.81,.025),key=lambda t:score(vy[vm],pred[vm],pr[vm],t)['probability_closure']['f1'])
        mets=score(vy[vm],pred[vm],pr[vm],cut)
        criterion=mets['gap_mae']/.035+(1-mets['probability_closure']['f1'])+.1*(1-mets['gap_correlation'])
        history.append(dict(epoch=epoch,criterion=float(criterion),validation=mets))
        if criterion<best:
            best=criterion;chosen=epoch;best_cut=float(cut)
            ckpt={k:v.detach().cpu().clone() for k,v in net.state_dict().items()}
    net.load_state_dict(ckpt);net.eval()
    torch.save(ckpt,ROOT/'model.pt');np.savez(ROOT/'normalization.npz',center=center,basis=basis,mu=mu,sd=sd,cut=best_cut,ids=IDS)
    report=dict(train_frames=counts,selected_epoch=chosen,validation=VAL,hidden=list(TEST),history=history,
        geometry='Normalized, based at landmark 2, unit length eye 33 to 263, y down. Observational 2D; not physical bone rotation.',
        near_contact_definition='Distance between inner-lip points 13 and 14 / eye span <= 0.016; provisional observed near-contact only',
        classifier_cut=best_cut,model_sha=sha(ROOT/'model.pt'),normalization_sha=sha(ROOT/'normalization.npz'),script_sha=sha(Path(__file__)),feature_source=str(SSL),
        tests={},comparison_unverified='Validation only.')
    reloaded=load(); diff_max=0.
    for tag in TEST:
        xx,y,m=source(tag);yp,pr=run(reloaded,xx);yf,_=run(state,xx)
        diff_max=max(diff_max,float(np.abs(yp-yf).max()))
        shuffled=rng.permutation(np.flatnonzero(m))
        report['tests'][tag]=dict(paired=score(y[m],yp[m],pr[m],best_cut),unpaired=score(y[m],yp[shuffled],pr[shuffled],best_cut),
                                  mean_gap_mae=float(np.abs(aperture(y[m])-gaps.mean()).mean()))
        write_motion(tag,yp,pr,best_cut)
    report['reloaded_max_abs_difference']=diff_max
    save_json(ROOT/'training.json',report);print(json.dumps(report['tests']),flush=True)
def load():
    d=np.load(ROOT/'normalization.npz');net=ShapeNet()
    net.load_state_dict(torch.load(ROOT/'model.pt',map_location='cpu',weights_only=True));net.eval()
    return net,d['center'],d['basis'],d['mu'],d['sd']
def write_motion(tag,y,pr,cut):
    np.savez_compressed(ROOT/(tag+'.npz'),shape=y,closed_probability=pr,closed_cut=cut,ids=IDS,fps=25)
