"""Independent source DXBC vs translated surface-color math, without the game."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess

import numpy as np

from native_makeup_math import evaluate,evaluate_properties
from native_shader_probe import OUT, BASE


def write_texture(path, pixels):
    h,w=pixels.shape[:2]
    path.write_bytes(struct.pack('<II',w,h)+np.asarray(pixels,dtype='<f4').tobytes())


def run_case(name, seed, texture_size, override=None):
    rng=np.random.default_rng(seed)
    folder=OUT/'gpu-inputs'/name;folder.mkdir(parents=True,exist_ok=True)
    c=rng.uniform(.03,.96,(38,4)).astype(np.float32)
    # All transforms are explicit test inputs. They are not guessed host data.
    for row in (13,24,31):c[row]=[.09,.13,.67,.72]
    c[37]=0  # Wrinkle branch is outside the translated surface-color block.
    if override:override(c)
    cb_sizes=[232,95,865,70,38,40,53]
    buffers=[np.zeros((n,4),np.float32) for n in cb_sizes]
    buffers[4]=c
    matrix=np.zeros((4,4),np.float32)
    matrix[0,0]=1.4;matrix[1,1]=.85;matrix[3,:2]=[.04,.06]
    buffers[5][:4]=matrix
    for i,b in enumerate(buffers):(folder/f'cb{i}.bin').write_bytes(b.astype('<f4').tobytes())
    textures={slot:rng.uniform(.01,.88,(texture_size,texture_size,4)).astype(np.float32)
              for slot in [8,9,10,14,15,16,17,18,21]}
    for i,b in textures.items():write_texture(folder/f't{i}.rgba32',b)
    size=32
    output=folder/'result.rgba32f'
    result=subprocess.run([str(OUT/'native-shader-runner.exe'),str(OUT/'native-makeup-slice.dxbc'),
                           str(folder),str(output),str(size)],capture_output=True,text=True)
    if result.returncode:raise RuntimeError(result.stdout+result.stderr)
    gpu=np.frombuffer(output.read_bytes(),dtype='<f4').reshape(size,size,4)
    y,x=np.mgrid[:size,:size]
    uv=np.stack([(x+.5)/size,(y+.5)/size],axis=-1).astype(np.float32)
    expected=evaluate(textures,c,uv,matrix)
    assert np.isfinite(gpu).all() and np.isfinite(expected).all()
    error=np.abs(gpu[...,:3]-expected)
    row={'name':name,'seed':seed,'texture_size':texture_size,'pixels':size*size,
         'max_abs_error':float(error.max()),'mean_abs_error':float(error.mean()),
         'native_output_sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
         'runner_stdout':result.stdout.strip()}
    if row['max_abs_error']>2e-5:
        at=np.unravel_index(error.argmax(),error.shape)
        print('MISMATCH',at,'native',gpu[at[:2]],'translated',expected[at[:2]])
        raise AssertionError(row)
    return row


def main():
    cases=[]
    for seed in range(8):cases.append(run_case(f'constant-{seed}',seed,1))
    for seed in range(4):cases.append(run_case(f'spatial-{seed}',100+seed,17))
    def saturation(c):
        c[25:29,3]=[0,1,.99,.005]
        c[14:20,3]=[0,1,.37,.99,.1,.7]
    cases.append(run_case('density-boundaries',999,1,saturation))
    report={'native_program_executed':True,'backend':'D3D11 WARP, no game process or game DLL',
            'runner_sha256':hashlib.sha256((OUT/'native-shader-runner.exe').read_bytes()).hexdigest(),
            'slice_sha256':hashlib.sha256((OUT/'native-makeup-slice.dxbc').read_bytes()).hexdigest(),
            'source_shader':'lx22standardcharactercustomface ForwardLit pixel program 16',
            'scope':'skin normalization, two lip layers, G/B/R eyeshadow, RGB blush, R/G eyebrow with square-root density',
            'cases':cases,'pixels_compared':sum(c['pixels'] for c in cases),
            'maximum_abs_error':max(c['max_abs_error'] for c in cases),
            'host_uniform_setup_verified':False,'full_game_appearance_verified':False}
    (OUT/'native-makeup-gpu-audit.json').write_text(json.dumps(report,indent=2),'utf8')
    print('NATIVE_MAKEUP_GPU_CHECK_PASS',report['pixels_compared'],report['maximum_abs_error'])


def verify_properties():
    names=[f'constant-{i}' for i in range(8)]+[f'spatial-{i}' for i in range(4)]+['density-boundaries']
    rows=[]
    size=32;y,x=np.mgrid[:size,:size];uv=np.stack([(x+.5)/size,(y+.5)/size],axis=-1).astype(np.float32)
    for name in names:
        folder=OUT/'gpu-inputs'/name
        c=np.frombuffer((folder/'cb4.bin').read_bytes(),dtype='<f4').reshape(-1,4)
        matrix=np.frombuffer((folder/'cb5.bin').read_bytes(),dtype='<f4').reshape(-1,4)[:4]
        textures={}
        for slot in [9,14,15,16,17]:
            data=(folder/f't{slot}.rgba32').read_bytes();w,h=struct.unpack_from('<II',data)
            textures[slot]=np.frombuffer(data[8:],dtype='<f4').reshape(h,w,4)
        result=folder/'surface.rgba32f'
        completed=subprocess.run([str(OUT/'native-shader-runner.exe'),str(OUT/'native-surface-slice.dxbc'),
                                  str(folder),str(result),str(size)],capture_output=True,text=True)
        if completed.returncode:raise RuntimeError(completed.stdout+completed.stderr)
        native=np.frombuffer(result.read_bytes(),dtype='<f4').reshape(size,size,4)
        expected=evaluate_properties(textures,c,uv,matrix)
        error=float(np.max(np.abs(native[...,:2]-expected)))
        assert np.isfinite(native).all() and error<2e-6,(name,error)
        assert np.all(native[...,2]==0) and np.all(native[...,3]==1)
        rows.append({'name':name,'max_abs_error':error})
    report={'scope':'native pre-lighting roughness and metallic', 'cases':rows,
            'runner_sha256':hashlib.sha256((OUT/'native-shader-runner.exe').read_bytes()).hexdigest(),
            'slice_sha256':hashlib.sha256((OUT/'native-surface-slice.dxbc').read_bytes()).hexdigest(),
            'pixels_compared':len(rows)*size*size,'maximum_abs_error':max(r['max_abs_error'] for r in rows),
            'source_version_migration_verified':False,'host_uniform_setup_verified':False}
    (OUT/'native-surface-gpu-audit.json').write_text(json.dumps(report,indent=2),'utf8')
    print('NATIVE_SURFACE_GPU_CHECK_PASS',report['pixels_compared'],report['maximum_abs_error'])


if __name__=='__main__':
    import sys
    if '--surface' in sys.argv:verify_properties()
    else:main()
