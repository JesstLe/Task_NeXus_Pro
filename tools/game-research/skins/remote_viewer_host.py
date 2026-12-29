"""Run an explicit remote maintenance script; credentials remain in memory."""
import argparse
import getpass
from pathlib import Path
import paramiko


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('script', type=Path)
    parser.add_argument('--host', required=True)
    parser.add_argument('--upload', nargs=2, metavar=('LOCAL', 'REMOTE'))
    args = parser.parse_args()
    password = getpass.getpass('SSH password: ')
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(args.host, username='root', password=password,
                   look_for_keys=False, allow_agent=False, timeout=15)
    password = None
    try:
        key = client.get_transport().get_remote_server_key()
        print('Server key:', key.get_name(), key.get_fingerprint().hex(), flush=True)
        if args.upload:
            with client.open_sftp() as sftp:
                sftp.put(args.upload[0], args.upload[1])
        _, stdout, stderr = client.exec_command(args.script.read_text('utf-8'), timeout=300)
        for line in stdout:
            print(line, end='', flush=True)
        error = stderr.read().decode('utf-8', errors='replace')
        if error:
            print(error, end='', flush=True)
        raise SystemExit(stdout.channel.recv_exit_status())
    finally:
        client.close()


if __name__ == '__main__':
    main()
