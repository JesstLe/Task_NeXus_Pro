"""Explicit, reversible reference sculpt; separate from decoded game values."""
import numpy as np

def calibrate(vertices, kind):
    v=np.array(vertices,dtype=float);x,y,z=v.T.copy();out=v.copy()
    front=np.clip((-y-.035)/.035,0,1)
    front=front*front*(3-2*front)
    if kind!='eyes':
        # Keep the eyeball spherical; open the surrounding lids instead.
        eye=np.exp(-((np.abs(x)-.0327)/.024)**4-((z-1.678)/.027)**4)*front
        out[:,2]+=.43*(z-1.678)*eye
    if kind=='skin':
        lip=np.exp(-(x/.026)**4-((z-1.627)/.016)**4)*front
        out[:,2]-=.003*lip
        out[:,0]+=.12*x*lip
        out[:,1]-=.0012*lip*np.exp(-((z-1.629)/.008)**2)
        jaw=np.exp(-((z-1.606)/.024)**4)*front
        out[:,0]+=.075*x*jaw
        out[:,2]-=.002*jaw
        nose=np.exp(-(x/.012)**4-((z-1.647)/.009)**4)*front
        out[:,0]+=.18*x*nose
    return out
