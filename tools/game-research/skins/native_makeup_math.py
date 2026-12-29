"""Surface-color block translated from original ForwardLit pixel program 16.

Arguments are GPU-ready constants and sampled textures, not inferred game host
bindings. This preserves the distinction between shader math and uniform setup.
"""
import numpy as np


def compose(samples, constants, uv_x):
    c = np.asarray(constants, dtype=np.float32)
    u = np.asarray(uv_x)
    def rgba(row):
        return c[row]
    def side(left, right):
        return np.where((u < .5)[..., None], c[right], c[left])
    def layer(base, target, amount):
        return base + np.asarray(amount)[..., None] * (target[..., :3] - base)
    base = samples[8][..., :3] * c[1, :3] * c[6, :3] * np.float32(4.651867)
    lip = samples[14]
    base = layer(base, rgba(10), lip[..., 0] * c[10, 3])
    base = layer(base, rgba(11), lip[..., 1] * c[11, 3])
    eye = samples[15]
    for mask, left, right in [(1,16,17),(2,18,19),(0,14,15)]:
        color = side(left, right)
        base = layer(base, color, eye[..., mask] * color[..., 3])
    blush = samples[16]
    for channel, row in enumerate((34,35,36)):
        base = layer(base, rgba(row), blush[..., channel] * c[row,3])
    brow = samples[17]
    # DXBC destination .zw plus resource swizzle .zwxy resolves to R/G.
    for channel, left, right in [(0,25,26),(1,27,28)]:
        color = side(left,right)
        weight = np.minimum(1, np.sqrt(np.maximum(0, brow[..., channel] * 2 * np.minimum(color[...,3], .99))))
        base = layer(base, color, weight)
    return base.astype(np.float32)


def sample_bilinear(image, uv):
    """Single-level D3D linear/clamp sampling with GPU texel-center convention."""
    h,w = image.shape[:2]
    xy = np.asarray(uv,dtype=np.float64) * [w,h] - .5
    lo = np.floor(xy).astype(np.int64)
    # D3D11_SUBTEXEL_FRACTIONAL_BIT_COUNT=8 in the Windows SDK.
    f = (np.rint((xy-lo)*256)/256).astype(np.float32)
    hi = lo+1
    x0,x1=np.clip(lo[...,0],0,w-1),np.clip(hi[...,0],0,w-1)
    y0,y1=np.clip(lo[...,1],0,h-1),np.clip(hi[...,1],0,h-1)
    top=image[y0,x0]+f[...,0,None]*(image[y0,x1]-image[y0,x0])
    bottom=image[y1,x0]+f[...,0,None]*(image[y1,x1]-image[y1,x0])
    return top+f[...,1,None]*(bottom-top)


def evaluate(textures, constants, uv, blush_matrix):
    c=np.asarray(constants,dtype=np.float32)
    folded=np.stack([np.minimum(uv[...,0],1-uv[...,0]),uv[...,1]],axis=-1)
    samples={8:sample_bilinear(textures[8],uv)}
    for slot,row,coords in [(14,13,uv),(15,24,folded),(17,31,folded)]:
        samples[slot]=sample_bilinear(textures[slot],(coords-c[row,:2])/c[row,2:])
    matrix=np.asarray(blush_matrix,dtype=np.float32)
    coords=folded[...,0,None]*matrix[0,:2]+folded[...,1,None]*matrix[1,:2]+matrix[3,:2]
    samples[16]=sample_bilinear(textures[16],coords)
    return compose(samples,c,uv[...,0])


def evaluate_properties(textures, constants, uv, blush_matrix):
    """Return roughness and metallic from the same native instruction prefix."""
    c=np.asarray(constants,dtype=np.float32)
    folded=np.stack([np.minimum(uv[...,0],1-uv[...,0]),uv[...,1]],axis=-1)
    sampled={}
    for slot,row,coords in [(14,13,uv),(15,24,folded),(17,31,folded)]:
        sampled[slot]=sample_bilinear(textures[slot],(coords-c[row,:2])/c[row,2:])
    matrix=np.asarray(blush_matrix,dtype=np.float32)
    sampled[16]=sample_bilinear(textures[16],folded[...,0,None]*matrix[0,:2]+folded[...,1,None]*matrix[1,:2]+matrix[3,:2])
    spec=sample_bilinear(textures[9],uv)
    rough=1-np.power(np.clip(spec[...,0],0,1),c[3,2])
    metal=np.full(rough.shape,c[7,0],dtype=np.float32)
    def side(left,right):return np.where((uv[...,0]<.5)[...,None],c[right],c[left])
    def blend(weight,r,m):
        nonlocal rough,metal
        rough=rough+weight*(r-rough);metal=metal+weight*(m-metal)
    for channel,color,r,m in [(0,10,2,0),(1,11,3,1)]:
        blend(sampled[14][...,channel]*c[color,3],c[12,r],c[12,m])
    er,em=side(22,23),side(20,21)
    for channel,left,right in [(1,16,17),(2,18,19),(0,14,15)]:
        color=side(left,right)
        blend(sampled[15][...,channel]*color[...,3],er[...,channel],em[...,channel])
    for channel,color in enumerate((34,35,36)):
        blend(sampled[16][...,channel]*c[color,3],c[33,channel],c[32,channel])
    br=side(29,30)
    for channel,left,right in [(0,25,26),(1,27,28)]:
        color=side(left,right)
        weight=np.minimum(1,np.sqrt(np.maximum(0,sampled[17][...,channel]*2*np.minimum(color[...,3],.99))))
        blend(weight,br[...,channel+2],br[...,channel])
    return np.stack([rough,metal],axis=-1).astype(np.float32)
