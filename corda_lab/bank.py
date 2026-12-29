#!/usr/bin/env python3
"""Read, verify and write planar little-endian GBK sound banks."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import wave

import numpy as np

MAGIC = b'GRAFBANK'
VERSION = 1
ALIGNMENT = 64
_HEADER = struct.Struct('<8sIIQQ')


class BankWriter:
    """Write a temporary file and publish only a complete bank."""

    def __init__(self, path):
        self.path = Path(path)
        fd, name = tempfile.mkstemp(prefix='.bank_', suffix='.tmp',
                                    dir=str(self.path.parent))
        self._temp = Path(name)
        self._f = os.fdopen(fd, 'wb')
        self._f.write(bytes(ALIGNMENT))
        self.regions = []

    def add(self, samples, **description):
        """Append a channels-by-frames array and its region metadata."""
        data = np.atleast_2d(np.asarray(samples)).astype('<f4')
        if not np.isfinite(data).all():
            raise ValueError('Non-finite samples')
        raw = data.tobytes()
        self._align()
        self.regions.append(dict(
            description, offset=self._f.tell(), frames=int(data.shape[1]),
            channels=int(data.shape[0]),
            sha256=hashlib.sha256(raw).hexdigest()))
        self._f.write(raw)

    def _align(self):
        remainder = -self._f.tell() % ALIGNMENT
        self._f.write(bytes(remainder))

    def close(self, description):
        self._align()
        text = json.dumps(dict(description, regions=self.regions),
                           ensure_ascii=False, allow_nan=False).encode()
        start = self._f.tell()
        self._f.write(text)
        self._f.seek(0)
        self._f.write(_HEADER.pack(MAGIC, VERSION, 0, start, len(text)))
        self._f.close()
        os.replace(str(self._temp), str(self.path))

    def cancel(self):
        self._f.close()
        if self._temp.exists():
            self._temp.unlink()


class Bank:
    """Load descriptors first and read individual sample regions on demand."""

    def __init__(self, path):
        self.path = Path(path)
        self.size = self.path.stat().st_size
        with open(str(self.path), 'rb') as f:
            header = f.read(_HEADER.size)
            if len(header) < _HEADER.size:
                raise ValueError('Truncated file')
            magic, version, _, start, body_length = _HEADER.unpack(header)
            if magic != MAGIC:
                raise ValueError('Invalid sound bank')
            if version != VERSION:
                raise ValueError('Unsupported version: %d' % version)
            if start + body_length != self.size or body_length > 64 << 20:
                raise ValueError('Incomplete or damaged file')
            f.seek(start)
            self.info = json.loads(f.read(body_length).decode())
        for r in self.info['regions']:
            end = r['offset'] + 4 * r['frames'] * r['channels']
            if r['offset'] < ALIGNMENT or r['offset'] % ALIGNMENT or end > start:
                raise ValueError('Region out of bounds')

    def read(self, region, verify=True):
        r = region
        with open(str(self.path), 'rb') as f:
            f.seek(r['offset'])
            raw = f.read(4 * r['frames'] * r['channels'])
        if verify and hashlib.sha256(raw).hexdigest() != r['sha256']:
            raise ValueError('Sample checksum mismatch for key %d' % r['root_note'])
        return np.frombuffer(raw, '<f4').reshape(r['channels'], r['frames'])

    def region(self, note, velocity=64):
        for r in self.info['regions']:
            if (r['notes'][0] <= note <= r['notes'][1] and
                    r['velocities'][0] <= velocity <= r['velocities'][1]):
                return r
        raise KeyError('Key %d absent' % note)


def write_wav(path, samples, fs):
    """Write 16-bit WAV, scaling only when the peak exceeds full scale."""
    y = np.atleast_2d(samples)
    peak = abs(y).max()
    y = y / peak if peak > 1 else y
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(y.shape[0])
        f.setsampwidth(2)
        f.setframerate(fs)
        f.writeframes((y.T * 32767).astype('<i2').tobytes())


def main():
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('file')
    p.add_argument('--extract', nargs=2, metavar=('NOTE', 'WAV'),
                   help='Export a MIDI key to WAV')
    p.add_argument('--velocity', type=int, default=64)
    a = p.parse_args()
    try:
        b = Bank(a.file)
        if a.extract:
            r = b.region(int(a.extract[0]), a.velocity)
            write_wav(a.extract[1], b.read(r) * r['gain'],
                       b.info['sample_rate'])
            print('Saved', a.extract[1])
            return
        for r in b.info['regions']:
            b.read(r)
    except (OSError, ValueError, KeyError) as exc:
        p.exit(1, 'Error {}\n'.format(exc))
    i = b.info
    print('{} | {} | {} Hz | {} regions | {:.1f} MiB | verified'.format(
        i['name'], i['content'], i['sample_rate'], len(i['regions']),
        b.size / 1048576))


if __name__ == '__main__':
    main()
