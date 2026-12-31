#!/usr/bin/env python3
"""Play a Corda impulse bank through a dedicated local grafited process."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import webbrowser

from bank import Bank
import corda_app as app

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'develop/output'


def default_bank():
    from candidate import Candidate
    import engine

    target = OUTPUT / 'warm-damped.gbk'
    if not target.exists():
        preset = engine.PIANO_RESONANCE_PRESETS[-1]
        print('Preparing 88 keys for the first launch…', flush=True)
        lab = app.Lab(Candidate)
        lab._export(engine.validate(preset['parameters']), 48000,
                    preset['name'], 'string_impulse',
                    21, 108, 1, 1, -80, target)
        if lab.export_status['status'] != 'complete':
            raise RuntimeError(lab.export_status)
    return target


@contextmanager
def instrument(bank, backend, port):
    from performance import Performance, connect

    tool = OUTPUT / 'grafite-node/corda_session'
    daemon = OUTPUT / 'daemon/grafited'
    with tempfile.TemporaryDirectory(dir=OUTPUT) as folder:
        session = Path(folder) / 'performance.json'
        subprocess.run([tool, 'performance', session, bank, '48000'], check=True)
        name = Bank(bank).info['name']
        command = [daemon, f'--session={session}', f'--corda-bank={bank}',
                   f'--backend={backend}', '--no-midi', '--listen=0']
        env = os.environ.copy()
        env.pop('GRAFITED_TOKEN', None)
        with subprocess.Popen(command, env=env,
                              start_new_session=True) as host:
            try:
                bridge = Performance(connect(host), name, host.terminate)
                try:
                    with app.create_server(port, bridge=bridge) as server:
                        yield server, host
                finally:
                    bridge.close()
            finally:
                host.terminate()
                try:
                    host.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    host.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--grafite', type=Path,
                        default=ROOT.parent / 'grafite')
    parser.add_argument('--bank', type=Path)
    parser.add_argument('--backend', choices=('null', 'coreaudio', 'alsa'),
                        default='null')
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    sys.path.insert(0, str(args.grafite.resolve() / 'python'))
    if not (OUTPUT / 'daemon/grafited').is_file():
        parser.error('Run ./audit/check_daemon.sh with the GRAFITE checkout')

    def stop(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    try:
        bank = args.bank.resolve() if args.bank else default_bank()
        with instrument(bank, args.backend, args.port) as (server, host):
            address = 'http://127.0.0.1:%d/' % server.server_port
            print(f'Corda performance at {address}  Ctrl+C to stop.',
                  flush=True)
            if not args.no_browser:
                webbrowser.open(address)
            server.timeout = 0.25
            while host.poll() is None:
                server.handle_request()
            raise RuntimeError('Daemon stopped. Restart the launcher.')
    except KeyboardInterrupt:
        print('Stopped.')
    except (ImportError, OSError, RuntimeError, ValueError,
            subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
