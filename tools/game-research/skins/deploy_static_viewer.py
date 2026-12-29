"""Reviewed one-shot server migration, sent through the authorized VNC console."""
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import tarfile
import time
import urllib.request

BASE=pathlib.Path('/opt/skin-viewer')
RELEASE=BASE/'releases/20261023-v2'
OLD=pathlib.Path('/opt/naumi-staging/evidence/public-web-20261009/MODIFIED_FILE.conf')
UNIT=pathlib.Path('/etc/systemd/system/naumi-staging-public.service')
DROP=pathlib.Path('/etc/systemd/system/naumi-staging-public.service.d/50-skin-viewer.conf')
NGINX='/usr/local/lib/naumi-staging-web/usr/sbin/nginx'
ORIGIN='https://chain-sword-viewer-20261023.lv1335765788.chatgpt.site'
EXPECTED='cc3f88c8fdface7e71cd5dd17be249123c54077fc738b02d3bf351ccd4d1b7e6'
APPS=['naumi-staging-app-1','naumi-staging-video-worker-1']


def run(args):
    return subprocess.run(args,check=True,text=True,capture_output=True).stdout


def blocks(text):
    # Match structural braces while preserving quoted strings and comments.
    depth=0;quote=None;comment=False;escape=False;starts=[];out=[]
    for i,c in enumerate(text):
        if comment:
            if c=='\n':comment=False
            continue
        if escape:escape=False;continue
        if c=='\\':escape=True;continue
        if quote:
            if c==quote:quote=None
            continue
        if c in "\"'":quote=c;continue
        if c=='#':comment=True;continue
        if c=='{':
            header=re.search(r'\bserver\s*$',text[:i])
            starts.append((i,header.start() if header else None));depth+=1
        elif c=='}':
            opening,start=starts.pop();depth-=1
            if start is not None:out.append((start,i+1,text[opening+1:i]))
    assert not starts and depth==0
    return out


def main():
    assert OLD.is_file() and UNIT.is_file()
    assert not DROP.exists(),'A deployment override already exists; inspect before replacing.'
    assert not RELEASE.exists(),'Release already exists; inspect before replacing.'
    old=OLD.read_text()
    candidates=[b for b in blocks(old) if re.search(r'listen\s+80\s+default_server\s*;',b[2])]
    assert len(candidates)==1
    a,b,_=candidates[0]
    newserver='''server {
        listen 80 default_server;
        server_name 179.236.104.112 _;
        root /opt/skin-viewer/current;
        index index.html;
        autoindex off;
        location ~ /\\. { deny all; }
        location / { try_files $uri $uri/ =404; }
        add_header X-Content-Type-Options nosniff always;
        add_header Referrer-Policy no-referrer always;
    }'''
    config=old[:a]+newserver+old[b:]
    assert old[:a]==config[:a] and old[b:]==config[a+len(newserver):]
    BASE.mkdir(exist_ok=True)
    backup=BASE/'backups/20261023-v2';backup.mkdir(parents=True,mode=0o700)
    shutil.copy2(OLD,backup/'original-nginx.conf')
    shutil.copy2(UNIT,backup/'original-gateway.service')
    (backup/'container-state.json').write_text(run(['docker','inspect','--format','{{json .State.Running}} {{json .HostConfig.RestartPolicy}}',*APPS]))
    print('Backup created; downloading public static assets.',flush=True)
    chunks=[]
    for i in range(2):
        target=BASE/f'part{i}.bin'
        run(['curl','--fail','--location','--silent','--show-error','--retry','2','--max-time','180',ORIGIN+f'/transfer/p{i}.bin','-o',str(target)])
        chunks.append(target.read_bytes())
        print(f'Downloaded part {i}.',flush=True)
    payload=b''.join(chunks)
    assert hashlib.sha256(payload).hexdigest()==EXPECTED,'Archive hash mismatch'
    archive=BASE/'release.tar.gz';archive.write_bytes(payload)
    RELEASE.mkdir(parents=True)
    with tarfile.open(archive) as tf:
        for member in tf.getmembers():
            target=(RELEASE/member.name).resolve()
            assert target.is_relative_to(RELEASE.resolve()) and member.isfile(),'Unsafe archive member'
        tf.extractall(RELEASE,filter='data')
    for p in RELEASE.rglob('*'):p.chmod(0o755 if p.is_dir() else 0o644)
    assert (RELEASE/'index.html').is_file() and (RELEASE/'yunqing.html').is_file()
    current=BASE/'current';assert not current.exists() and not current.is_symlink()
    current.symlink_to(RELEASE,target_is_directory=True)
    conf=BASE/'nginx.conf';conf.write_text(config)
    print(run([NGINX,'-e','stderr','-t','-c',str(conf)]),flush=True)
    DROP.parent.mkdir(exist_ok=True)
    DROP.write_text('[Unit]\nDescription=Model viewer public web gateway\n[Service]\nExecStart=\nExecStart='+NGINX+' -e stderr -c '+str(conf)+' -g "daemon off;"\nExecReload=\nExecReload='+NGINX+' -e stderr -c '+str(conf)+' -s reload\n')
    changed=False
    try:
        run(['systemctl','daemon-reload']);changed=True
        run(['systemctl','restart','naumi-staging-public'])
        run(['systemctl','is-active','naumi-staging-public'])
        for endpoint,marker in [('/',b'./app.js'),('/yunqing.html','已恢复部件'.encode()),('/yunqing.js',b'async function main'),('/yunqing/model.json',b'"meshes"')]:
            req=urllib.request.Request('http://127.0.0.1'+endpoint,headers={'Host':'179.236.104.112'})
            with urllib.request.urlopen(req,timeout=15) as response:
                assert response.status==200 and marker in response.read(4096),endpoint
        assert OLD.read_text()==old,'Original evidence config changed'
    except Exception:
        DROP.unlink(missing_ok=True)
        if changed:
            run(['systemctl','daemon-reload']);run(['systemctl','restart','naumi-staging-public'])
        raise
    print('New site healthy. Stopping the two authorized Naumi application containers.',flush=True)
    run(['docker','stop','--time','30',*APPS])
    stopped=run(['docker','inspect','--format','{{.Name}} {{.State.Running}}',*APPS])
    assert all(line.endswith(' false') for line in stopped.splitlines()),stopped
    report={'release':str(RELEASE),'sha256':EXPECTED,'backup':str(backup),'gateway':'naumi-staging-public','nginx_test':'passed','local_http':'passed','other_virtual_hosts':'preserved','stopped':stopped.splitlines(),'database':'untouched'}
    (BASE/'deployment.json').write_text(json.dumps(report,indent=2))
    print('DEPLOYED '+json.dumps(report),flush=True)


if __name__=='__main__':main()
