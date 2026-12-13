from motion import *
def prepare(s):
    if Path('camera.npz').exists():raise FileExistsError('camera.npz')

    atlas=np.load('atlas.npz');index=atlas['spans']
    assert index.min()>=500
    emb=s.SSL/'camera.npy'
    assert sha(emb)==json.loads(read(emb.with_suffix('.json')))['feature_sha256']
    pred,contact=s.run(s.load(),np.load(emb)[index].astype('f'))
    q=atlas['q'][index]
    obs=np.linalg.norm(q[:,13]-q[:,14],axis=1)
    p=np.r_[.002,np.arange(.01,1,.01),.998]
    lo,hi=np.quantile(contact,[np.mean(obs>=.022),np.mean(obs>=.012)])
    x=np.quantile(s.aperture(pred),p)
    y=np.quantile(obs,p)
    np.savez('camera.npz',prediction=x,actual=y,low=lo,high=hi)
    write('camera.json',dict(episode='camera',frame_start=int(index[0]),frame_end_exclusive=int(index[-1])+1,
            frozen_weights=sha(TRAINED/'model.pt'),audio_encoder_features=sha(emb),code=sha(__file__),
            gap_in=x.tolist(),gap_out=y.tolist(),low=lo,high=hi,sha=sha('camera.npz')))
    print('control',lo,hi,'median',np.median(x),np.median(y))
