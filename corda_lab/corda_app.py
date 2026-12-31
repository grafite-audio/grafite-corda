#!/usr/bin/env python3
"""Serve the local Corda physical modelling lab. Press Ctrl+C to stop."""

import argparse
from collections import OrderedDict
import datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import threading
import webbrowser

try:
    import numpy as np
except ImportError:
    sys.exit('NumPy required. Run python3 -m pip install numpy')

import bank
import engine
import legacy

ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'web'
CONFIG = legacy.storage(ROOT, 'configurations')
BANKS = legacy.storage(ROOT, 'banks')
MIME_TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
        '.js': 'text/javascript; charset=utf-8', '.svg': 'image/svg+xml'}
FORMAT = 'corda.configuration'
MAX_BODY = 1 << 18
MAX_CACHE = 500 << 20


class Superseded(Exception):
    """The active instrument has changed."""


def file_name(text):
    """Validate a file stem without accepting paths."""
    text = text.strip() if isinstance(text, str) else ''
    if not re.fullmatch(r"[\w][\w .()'-]{0,59}", text) or text.endswith('.'):
        raise ValueError('Invalid name. Use letters, digits, spaces, hyphens or underscores')
    return text


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=str(path.parent), prefix='.tmp_')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
        os.replace(name, str(path))
    except BaseException:
        os.unlink(name)
        raise


class Lab:
    """Share instruments and cached note responses between requests."""

    def __init__(self, model=engine.Instrument):
        self.model = model
        self.lock = threading.Lock()
        self.instruments = OrderedDict()
        self.note_cache = OrderedDict()
        self.cache_bytes = 0
        self.active = None
        self.locks = {}
        self.slots = threading.Semaphore(max(1, min(4, (os.cpu_count() or 2))))
        self.export_status = {'status': 'idle'}
        self.cancel = threading.Event()

    def prepare(self, parameters, fs):
        p = engine.validate(parameters)
        id = self.model.fingerprint(p, fs)
        with self.lock:
            s = self.instruments.get(id)
            if s is None:
                s = self.instruments[id] = self.model(p, fs)
                while len(self.instruments) > 6:
                    old, _ = self.instruments.popitem(last=False)
                    for k in [k for k in self.note_cache if k[0] == old]:
                        self.cache_bytes -= self.note_cache.pop(k)[0].nbytes
            self.instruments.move_to_end(id)
            self.active = id
        return s

    def instrument(self, id):
        with self.lock:
            s = self.instruments.get(id)
        if s is None:
            raise Superseded()
        return s

    def note(self, id, midi, active_only=True):
        """Return a float32 response and the note and reference energies."""
        s = self.instrument(id)
        key = (id, midi)
        with self.lock:
            lock = self.locks.setdefault(key, threading.Lock())
        try:
            with lock:
                with self.lock:
                    voice = self.note_cache.get(key)
                    if voice:
                        self.note_cache.move_to_end(key)
                if not voice:
                    with self.slots:
                        if active_only and self.active != id:
                            raise Superseded()
                        y = s.string_response(midi)
                        voice = (y.astype('<f4'), s.bands(y))
                    with self.lock:
                        if id in self.instruments:
                            self.note_cache[key] = voice
                            self.cache_bytes += voice[0].nbytes
                        while self.cache_bytes > MAX_CACHE and len(self.note_cache) > 1:
                            _, v = self.note_cache.popitem(last=False)
                            self.cache_bytes -= v[0].nbytes
        finally:
            with self.lock:
                self.locks.pop(key, None)
        return voice[0], voice[1], s.reference_bands()

    def export_bank(self, request):
        r = request
        p = engine.validate(r.get('parameters'))
        fs = r.get('fs')
        if fs not in engine.SAMPLE_RATES:
            raise ValueError('Unsupported sample rate')
        name = file_name(r.get('name'))
        mode = r.get('content')
        if mode not in ('final_audio', 'string_impulse'):
            raise ValueError('Invalid bank content')
        first, last, step = r.get('first'), r.get('last'), r.get('step')
        levels, threshold = r.get('levels'), r.get('threshold')
        if (not all(type(v) is int for v in (first, last, step, levels, threshold)) or
                not engine.MIN_NOTE <= first <= last <= engine.MAX_NOTE or
                step not in (1, 2, 3, 4) or levels not in (1, 2, 3, 4, 5) or
                not -120 <= threshold <= -30):
            raise ValueError('Invalid export options')
        path = BANKS / (name + '.gbk')
        if path.exists() and not r.get('overwrite'):
            raise FileExistsError('A bank with this name already exists')
        with self.lock:
            if self.export_status['status'] == 'running':
                raise ValueError('Another export is running')
            self.cancel.clear()
            self.export_status = {'status': 'running', 'completed': 0, 'total': 1}
        threading.Thread(target=self._export, daemon=True, args=(
            p, fs, name, mode, first, last, step, levels, threshold,
            path)).start()

    def _export(self, p, fs, name, mode, first, last, step, levels, threshold,
                 path):
        writer = None
        try:
            BANKS.mkdir(parents=True, exist_ok=True)
            s = self.model(p, fs)
            writer = bank.BankWriter(path)
            roots = list(range(first, last + 1, step))
            ref = s.reference_bands()
            if mode == 'string_impulse':
                levels = 1
            for i, midi in enumerate(roots):
                if self.cancel.is_set():
                    raise InterruptedError()
                y = s.string_response(midi, threshold)
                g = s.gain(p, midi, s.bands(y), ref, fs)
                lower = first if i == 0 else midi - (step - 1) // 2
                upper = (last if i == len(roots) - 1
                        else roots[i + 1] - (step - 1) // 2 - 1)
                common = dict(root_note=midi, notes=[lower, upper],
                              root_frequency=engine.frequency(midi, p['a4']))
                for k in range(levels):
                    vel = [1 + 127 * k // levels, 127 * (k + 1) // levels]
                    if mode == 'string_impulse':
                        writer.add(y, velocities=[1, 127], gain=g, **common)
                    else:
                        force = (p['force'] / 100 if levels == 1
                                 else (k + 0.5) / levels)
                        writer.add(
                            g * s.render(y, midi, force),
                            velocities=vel, gain=1.0, force=force, **common)
                with self.lock:
                    self.export_status = {'status': 'running', 'completed': i + 1,
                                         'total': len(roots)}
            info = {
                'format': 'grafite.sample_bank', 'schema_version': 1,
                'name': name, 'content': mode, 'sample_rate': fs,
                'sample_type': 'float32le', 'layout': 'planar',
                'created': dt.datetime.now(dt.timezone.utc).isoformat(
                    timespec='seconds'),
                'generator': {'name': 'corda_lab', 'engine': s.engine},
                'configuration': configuration_document(name, p, s.engine)}
            if mode == 'string_impulse':
                info['body'] = body(s)
            writer.close(info)
            writer = None
            result = {'status': 'complete', 'file': str(path),
                     'mib': round(path.stat().st_size / 1048576, 1),
                     'regions': len(roots) * levels}
        except InterruptedError:
            result = {'status': 'cancelled'}
        except Exception as exc:
            result = {'status': 'error', 'message': str(exc) or repr(exc)}
        finally:
            if writer:
                writer.cancel()
        with self.lock:
            self.export_status = result


def body(s):
    """Serialize the discrete board resonators for impulse banks."""
    if not s.soundboard.enabled:
        return {'type': 'none', 'modes': []}
    _, g, a1, a2 = s.soundboard.coefficients()
    return {'type': 'modal', 'modes': [
        {'frequency': m[0], 'q': m[1], 'g': float(g[i]), 'a1': float(a1[i]),
         'a2': float(a2[i]), 'gain': [m[3] / m[2], m[4] / m[2]]}
        for i, m in enumerate(s.soundboard.modes.tolist())]}


def configuration_document(name, parameters, engine=engine.VERSION):
    return {'format': FORMAT, 'version': 1, 'engine': engine,
            'name': name, 'parameters': parameters}


def read_document(data):
    """Read a saved configuration and migrate legacy parameter names."""
    if not isinstance(data, dict) or data.get('format') not in (
            FORMAT, legacy.FORMAT):
        raise ValueError('Invalid Corda configuration')
    if data.get('version') != 1:
        raise ValueError('Unsupported configuration version')
    p = engine.validate(legacy.normalize(data.get('parameters')))
    if data.get('engine') == 1:
        for id, old in (('leveling', 50), ('tilt', 0)):
            if p[id] == old:
                p[id] = float(engine.DEFAULTS[id])
    return {'name': str(data.get('name', ''))[:60], 'parameters': p}


class RequestHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    lab = None
    performance = None

    def log_message(self, *args):
        pass

    def _send(self, code, kind, data):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; style-src 'self' 'unsafe-inline';"
                         " frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, data, code=200):
        self._send(code, 'application/json; charset=utf-8',
                    json.dumps(data, ensure_ascii=False).encode())

    def _audio(self, info, samples):
        text = json.dumps(info).encode()
        text += b' ' * (-(len(text) + 4) % 4)
        self._send(200, 'application/octet-stream',
                    struct.pack('<I', len(text)) + text +
                    np.ascontiguousarray(samples).tobytes())

    def _is_local(self):
        """Reject unexpected hosts and cross-origin requests."""
        port = self.server.server_address[1]
        host = {'127.0.0.1:%d' % port, 'localhost:%d' % port}
        origin = self.headers.get('Origin')
        return (self.headers.get('Host') in host and
                (origin is None or origin in {'http://' + h for h in host}))

    def _handle(self, action):
        try:
            if not self._is_local():
                self.close_connection = True
                return self._json({'error': 'Request denied'}, 403)
            action()
        except Superseded:
            self._json({'error': 'superseded'}, 409)
        except FileExistsError as exc:
            self._json({'error': str(exc), 'exists': True}, 409)
        except (ValueError, KeyError, TypeError) as exc:
            self._json({'error': str(exc)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except OSError as exc:
            self._json({'error': str(exc)}, 500)

    def do_GET(self):
        self._handle(self._get)

    def do_POST(self):
        self._handle(self._post)

    def _get(self):
        route, _, query_string = self.path.partition('?')
        q = dict(v.split('=', 1) for v in query_string.split('&') if '=' in v)
        if self.performance and route == '/api/schema':
            return self._json({'performance': self.performance.info})
        if self.performance and route.startswith('/api/'):
            return self._json({'error': 'Not found'}, 404)
        if route == '/api/schema':
            return self._json({'parameters': engine.PARAMETERS,
                               'factory': engine.LAB_PRESETS,
                               'level': self.lab.model.level,
                               'engine': self.lab.model.engine,
                               'centers': engine.CENTERS.tolist(),
                               'directory': str(BANKS)})
        if route == '/api/note':
            midi = int(q['m'])
            if not engine.MIN_NOTE <= midi <= engine.MAX_NOTE:
                raise ValueError('Key outside keyboard range')
            y, bands, ref = self.lab.note(q['id'], midi)
            return self._audio({'bands': bands.tolist(),
                                'reference': ref.tolist()}, y)
        if route == '/api/soundboard':
            s = self.lab.instrument(q['id'])
            h = s.board_impulse().astype('<f4')
            f, db = s.soundboard.curve()
            return self._audio({'frame': h.shape[1], 'enabled': s.soundboard.enabled,
                                'modes': len(s.soundboard.modes), 'f': f.tolist(),
                                'db': np.round(db, 2).tolist()}, h)
        if route == '/api/configurations':
            names = sorted((f.stem for f in CONFIG.glob('*.json')),
                          key=str.casefold) if CONFIG.is_dir() else []
            return self._json(names)
        if route == '/api/export_status':
            with self.lab.lock:
                return self._json(self.lab.export_status)
        name = 'index.html' if route == '/' else route[1:]
        file = WEB / name
        if '/' in name or file.suffix not in MIME_TYPES or not file.is_file():
            return self._json({'error': 'Not found'}, 404)
        self._send(200, MIME_TYPES[file.suffix], file.read_bytes())

    def _post(self):
        body_length = int(self.headers.get('Content-Length') or 0)
        if self.headers.get('X-Corda') != '1' or not 0 < body_length <= MAX_BODY:
            self.close_connection = True
            return self._json({'error': 'Invalid request'}, 400)
        r = json.loads(self.rfile.read(body_length).decode())
        if not isinstance(r, dict):
            raise ValueError('Invalid request')
        if self.performance:
            if self.path != '/api/performance':
                return self._json({'error': 'Not found'}, 404)
            return self._json(self.performance.request(r))
        if self.path == '/api/prepare':
            s = self.lab.prepare(r.get('parameters'), r.get('fs'))
            return self._json({'id': s.id, 'strings': [
                s.string_count(m) for m in
                range(engine.MIN_NOTE, engine.MAX_NOTE + 1)]})
        if self.path == '/api/analysis':
            p = engine.validate(r.get('parameters'))
            midi = r.get('note')
            if type(midi) is not int or not 21 <= midi <= 108:
                raise ValueError('Invalid key')
            y, _, _ = self.lab.note(r.get('id'), midi)
            return self._json(engine.analyze(
                self.lab.instrument(r.get('id')), y, midi, p))
        if self.path == '/api/save':
            name = file_name(r.get('name'))
            file = CONFIG / (name + '.json')
            if file.exists() and not r.get('overwrite'):
                raise FileExistsError('A configuration already exists with '
                                      'this name')
            doc = configuration_document(
                name, engine.validate(r.get('parameters')), self.lab.model.engine)
            write_atomic(file, json.dumps(doc, indent=2, ensure_ascii=False))
            return self._json({'name': name, 'file': str(file)})
        if self.path == '/api/load':
            file = CONFIG / (file_name(r.get('name')) + '.json')
            if not file.is_file():
                raise ValueError('Configuration not found')
            return self._json(read_document(
                json.loads(file.read_text(encoding='utf-8'))))
        if self.path == '/api/import_config':
            return self._json(read_document(r.get('configuration_document')))
        if self.path == '/api/export_bank':
            self.lab.export_bank(r)
            return self._json({'status': 'running'})
        if self.path == '/api/cancel':
            self.lab.cancel.set()
            return self._json({})
        return self._json({'error': 'Not found'}, 404)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_server(port, model=engine.Instrument, bridge=None):
    class Handler(RequestHandler):
        lab = Lab(model) if bridge is None else None
        performance = bridge
    return Server(('127.0.0.1', port), Handler)


def main():
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--port', legacy.PORT_OPTION, type=int, default=8765)
    p.add_argument('--no-browser', action='store_true')
    selection = p.add_mutually_exclusive_group()
    selection.add_argument('--engine', type=int, choices=(2, 3), default=2,
                           help='Playback and export engine (default 2)')
    selection.add_argument('--candidate', action='store_true',
                           help='Alias for --engine 3')
    a = p.parse_args()
    model = engine.Instrument
    if a.candidate or a.engine == 3:
        from candidate import Candidate
        model = Candidate
    try:
        server = create_server(a.port, model)
    except OSError:
        server = create_server(0, model)
    address = 'http://127.0.0.1:%d/' % server.server_address[1]
    print('Corda is running at {}\nPress Ctrl+C to stop.'.format(address),
          flush=True)
    if not a.no_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
