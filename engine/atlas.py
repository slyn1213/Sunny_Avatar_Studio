"""Keep a single shot and work in a nose / outer-eye coordinate system."""
from motion import *
import cv2,subprocess as sp
from jaw import patch_origins
cv2.setNumThreads(2)
W,H=192,116
S=200.
X,Y=W/2,H/2
BASE=250
def map_video():
    r=np.load(CORPUS/'camera.npz')
    pts=(r['landmarks']*[720,1920*694/1040]-[0,330*694/1040]).astype('f')
    v=pts[:,263]-pts[:,33]
    scale=np.linalg.norm(v,axis=1)
    ex=v/scale[:,None];ey=np.stack([-ex[:,1],ex[:,0]],1)
    rot=np.stack([ex,ey],1)
    nose=pts[:,2]
    q=(pts-nose[:,None])@rot.transpose(0,2,1)/scale[:,None,None]
    yawpitch=-q[:,[33,263]].mean(1)
    # Track per-frame face motion, keep the mouth registered to the base of the nose.
    # Denoise only small landmark residuals to avoid adding camera motion.
    A=rot*(S/scale[:,None,None])
    move=patch_origins(q)-(A@nose[:,:,None])[:,:,0]
    M=np.concatenate([A,move[:,:,None]],axis=2).astype('f')
    return q,yawpitch,M,r['valid']
