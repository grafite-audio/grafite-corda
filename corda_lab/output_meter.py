"""Private, best-effort stereo sample peaks from the Performance limiter."""

from contextlib import contextmanager
import math
import os
import socket
import struct

_PACKET = struct.Struct('=fff')
_FD = 'GRAFITE_CORDA_METER_FD'


@contextmanager
def meter_link():
    """Pass only the sending end to grafited. No network listener."""
    env = os.environ.copy()
    env.pop('GRAFITED_TOKEN', None)
    env.pop(_FD, None)
    try:
        reader, writer = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    except (AttributeError, OSError):
        yield None, dict(env=env)
        return
    with reader, writer:
        reader.setblocking(False)
        writer.setblocking(False)
        env[_FD] = str(writer.fileno())
        yield reader, dict(env=env, pass_fds=(writer.fileno(),))


def read_meter(reader):
    """Combine pending windows. No reading and digital silence are distinct."""
    if reader is None:
        return None
    left = right = 0.0
    gain = 1.0
    found = False
    for _ in range(256):
        try:
            packet = reader.recv(_PACKET.size + 1)
        except OSError:
            break
        if len(packet) != _PACKET.size:
            continue
        a, b, g = _PACKET.unpack(packet)
        if not (0 <= a <= 1 and 0 <= b <= 1 and 0 < g <= 1):
            continue
        left = max(left, a)
        right = max(right, b)
        gain = min(gain, g)
        found = True
    if not found:
        return None

    def db(value):
        return round(20 * math.log10(value), 1) if value else None

    return dict(left=db(left), right=db(right), reduction=abs(db(gain)))
