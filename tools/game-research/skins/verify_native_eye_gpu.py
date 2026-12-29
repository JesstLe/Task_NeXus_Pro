"""Native DXBC vs view-dependent iris UV rules at varied eyes and view angles."""
import json
import hashlib
import subprocess
import numpy as np
from native_shader_probe import OUT
from native_eye_math import iris_uv


def main():
    n=32;y,x=np.mgrid[:n,:n];uv=np.stack([(x+.5)/n,(y+.5)/n],axis=-1).astype(np.float32)
    rows=[]
    for angle in [0,15,40,65]:
        for side in [0,1]:
            for pupil in [.03,.5,.95]:
                name=f'angle{angle}-side{side}-pupil{pupil}'
                folder=OUT/'eye-gpu-inputs'/name;folder.mkdir(parents=True,exist_ok=True)
                c=np.zeros((31,4),np.float32)
                c[4]=[2.5,.32,.43,.7];c[5]=[.08,.49,pupil,0];c[6,1]=.18
                (folder/'cb4.bin').write_bytes(c.tobytes())
                a=np.deg2rad(angle);view=np.array([np.sin(a)*.8,np.sin(a)*.6,np.cos(a)],np.float32)
                (folder/'test-view.bin').write_bytes(np.r_[view,np.float32(side)].astype('<f4').tobytes())
                result=folder/'result.rgba32f'
                p=subprocess.run([str(OUT/'native-shader-runner.exe'),str(OUT/'native-eye-uv-slice.dxbc'),str(folder),str(result),str(n)],capture_output=True,text=True)
                if p.returncode:raise RuntimeError(p.stdout+p.stderr)
                native=np.frombuffer(result.read_bytes(),dtype='<f4').reshape(n,n,4)
                expected=iris_uv(uv,.32,.43,pupil,.18,side,view,.08,2.5,.7)
                error=float(np.max(np.abs(native[...,:2]-expected)))
                # Extreme pupil powers create UVs hundreds of texture widths
                # outside the iris. Compare their FP32-relative error as well
                # as absolute error in the actual sampled [0,1] iris region.
                relative=float(np.max(np.abs(native[...,:2]-expected)/np.maximum(1,np.abs(expected))))
                active=np.all((expected>=0)&(expected<=1),axis=-1)
                active_error=float(np.max(np.abs(native[...,:2]-expected)[active])) if active.any() else 0
                assert np.isfinite(native).all() and relative<2e-6 and active_error<2e-6,(name,error,relative,active_error)
                rows.append({'name':name,'max_abs_error':error,'max_relative_error':relative,
                             'active_iris_max_abs_error':active_error,'view':view.tolist()})
    report={'source_shader':'lx22standardcharactereye pixel program 8',
            'runner_sha256':hashlib.sha256((OUT/'native-shader-runner.exe').read_bytes()).hexdigest(),
            'slice_sha256':hashlib.sha256((OUT/'native-eye-uv-slice.dxbc').read_bytes()).hexdigest(),
            'scope':'view-dependent refraction, asymmetric iris/pupil values, radial UV warp',
            'cases':rows,'pixels_compared':len(rows)*n*n,'maximum_abs_error':max(r['max_abs_error'] for r in rows),
            'active_iris_maximum_abs_error':max(r['active_iris_max_abs_error'] for r in rows),
            'maximum_relative_error':max(r['max_relative_error'] for r in rows),
            'native_runtime_vertex_input_setup_verified':False,'native_BRDF_ported':False}
    (OUT/'native-eye-gpu-audit.json').write_text(json.dumps(report,indent=2),'utf8')
    print('NATIVE_EYE_GPU_CHECK_PASS',report['pixels_compared'],report['active_iris_maximum_abs_error'],report['maximum_relative_error'])


if __name__=='__main__':main()
