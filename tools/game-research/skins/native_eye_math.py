"""Full view-dependent iris UV prefix, translated from native pixel shader 8."""
import numpy as np


def iris_uv(uv,diameter_left,diameter_right,pupil_left,pupil_right,side,view,
            depth_offset,parallax_depth,ior,normal=(0,0,1),tangent=(1,0,0),bent=(0,0,1)):
    uv=np.asarray(uv,dtype=np.float32)
    n,t,b,view=[np.asarray(x,dtype=np.float32) for x in (normal,tangent,bent,view)]
    diameter=diameter_right+(diameter_left-diameter_right)*side
    pupil=pupil_right+(pupil_left-pupil_right)*side
    if diameter<=0:raise ValueError('zero iris diameter is outside the audited sampler domain')
    depth=1-depth_offset
    layer=(1-np.abs(np.float32(depth*diameter))**np.float32(.3))*.95+.05
    radius=np.linalg.norm(uv-.5,axis=-1)
    thickness=np.maximum((.5-radius)*2-(1-diameter*depth),0)*layer*parallax_depth
    ndv=np.dot(n,view)
    refracted=(ior*ndv-np.sqrt(1+ior*ior*(ndv*ndv-1)))*n-ior*view
    displacement=(thickness/(np.dot(view,b)**2*.675+.325))[...,None]*refracted
    tx=t-np.dot(t,b)*b;tx=tx/np.linalg.norm(tx)
    ty=np.cross(t,b)
    offset=np.stack([np.sum(tx*displacement,axis=-1),np.sign(side-.5)*np.sum(ty*displacement,axis=-1)],axis=-1)
    local=(uv+diameter*offset-.5)/diameter
    radius=np.linalg.norm(local,axis=-1)
    result=.5+local/np.maximum(radius[...,None],1e-30)*(.5*np.power(2*radius,.2+4.8*pupil))[...,None]
    return result.astype(np.float32)
