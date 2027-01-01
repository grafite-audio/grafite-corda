"""Local Performance bank selection. Only opaque IDs cross the web API."""

from contextlib import ExitStack
from hashlib import sha256
import secrets
import subprocess
import threading

from bank import Bank
import corda_app as app
import engine


def describe(path):
    """Read metadata only. The native session tool validates all samples."""
    if path.is_symlink() or not path.is_file():
        raise ValueError('Missing bank')
    info = Bank(path).info
    if info['content'] != 'string_impulse' or info['sample_rate'] != 48000:
        raise ValueError('Requires a 48 kHz impulse bank')
    name = info['name']
    if not isinstance(name, str) or not name.strip():
        raise ValueError('Missing name')
    name.encode('utf-8')
    notes = set()
    for region in info['regions']:
        low, high = region['notes']
        if not 0 <= low <= high <= 127:
            raise ValueError('Invalid key range')
        notes.update(range(max(low, 21), min(high, 108) + 1))
    return dict(name=name[:100], low=min(notes), high=max(notes),
                keys=len(notes), regions=len(info['regions']))


def prepare(path, preset):
    """Cache factory exports only. Never replace a user export."""
    from candidate import Candidate

    if path.is_symlink():
        raise ValueError('Unexpected bank link')
    if not path.exists():
        lab = app.Lab(Candidate)
        lab._export(engine.validate(preset['parameters']), 48000,
                    preset['name'], 'string_impulse', 21, 108, 1, 1, -80, path)
        if lab.export_status['status'] != 'complete':
            raise RuntimeError('Factory export failed')
    return path


class Picker:
    """Serialize start, stop and control for one dedicated Performance host."""

    def __init__(self, output, backend, launch):
        self.backend = backend
        self.launch = launch
        self.lock = threading.Lock()
        self.stack = ExitStack()
        self.bridge = None
        self.closed = False
        self.preference = output / 'performance-bank.txt'
        self.factory = {
            'piano': (output / 'warm-damped.gbk',
                      engine.PIANO_RESONANCE_PRESETS[-1]),
            'guitar': (output / 'factory-guitar.gbk',
                       engine.FACTORY_PRESETS[4]),
        }
        self.paths = {}

    def _catalog(self):
        rows = []
        paths = {}
        for key, (path, preset) in self.factory.items():
            rows.append(dict(id=key, name=preset['name'], source='Factory',
                             keys=88, low=21, high=108, regions=88,
                             prepare=not path.exists()))
        skipped = 0
        for path in sorted(app.BANKS.glob('*.gbk')):
            try:
                key = sha256(path.name.encode('utf-8')).hexdigest()
                entry = describe(path)
            except (OSError, ValueError, TypeError, KeyError, IndexError,
                    OverflowError, RecursionError):
                skipped += 1
                continue
            paths[key] = path
            rows.append(dict(id=key, source=path.name, **entry))
        self.paths = paths
        try:
            last = self.preference.read_text(encoding='ascii').strip()
        except (OSError, UnicodeError):
            last = ''
        selected = last if last in paths or last in self.factory else 'piano'
        return dict(banks=rows, selected=selected, backend=self.backend,
                    skipped=skipped, missing=bool(last and selected != last))

    def _stop(self):
        self.bridge = None
        self.stack.close()

    def _check_host(self):
        if self.bridge is not None and self.host.poll() is not None:
            self._stop()

    @property
    def info(self):
        with self.lock:
            self._check_host()
            if self.bridge is None:
                return self._catalog()
            return dict(self.bridge.info, instance=self.instance,
                        details=self.details)

    def _start(self, key):
        if not isinstance(key, str) or (key not in self.factory
                                        and key not in self.paths):
            raise ValueError('Bank unavailable. Refresh the list.')
        try:
            path = (prepare(*self.factory[key]) if key in self.factory
                    else self.paths[key])
            details = describe(path)
            with ExitStack() as pending:
                bridge, host = pending.enter_context(
                    self.launch(path, self.backend))
                if host.poll() is not None:
                    raise RuntimeError('Daemon stopped')
                self.instance = secrets.token_hex(16)
                self.details = details
                self.bridge, self.host = bridge, host
                self.stack = pending.pop_all()
        except (OSError, ValueError, KeyError, IndexError, TypeError,
                RuntimeError, OverflowError, ImportError,
                subprocess.SubprocessError) as e:
            print(f'Bank startup failed: {e}', flush=True)
            message = ('Could not load this bank. Check the GBK and audio '
                       'backend or select another instrument.')
            raise ValueError(message) from None
        try:
            app.write_atomic(self.preference, key)
        except OSError:
            self.details['unsaved'] = True
        return {}

    def request(self, data):
        with self.lock:
            if self.closed:
                raise ValueError('Launcher stopped')
            self._check_host()
            action = data.get('action')
            if self.bridge is None:
                if action == 'load':
                    return self._start(data.get('id'))
                raise ValueError('Refresh to select an instrument.')
            if action == 'load':
                raise ValueError('An instrument is open. Refresh the page.')
            if action == 'connect' and data.get('instance') != self.instance:
                raise ValueError('Instrument changed. Refresh the page.')
            if action == 'stop':
                self.bridge.request(dict(action='disconnect',
                                         owner=data.get('owner')))
                self._stop()
                return {}
            return self.bridge.request(data)

    def close(self):
        with self.lock:
            self.closed = True
            self._stop()
