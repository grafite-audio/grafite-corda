"""One browser owner for a dedicated Corda session in grafited."""

import secrets
import threading
import time

import grafite_client as sdk
from output_meter import read_meter


def connect(process):
    """Select only the daemon launched for this lab, even with other hosts."""
    deadline = time.monotonic() + 30
    while process.poll() is None and time.monotonic() < deadline:
        for record in sdk.discover():
            if record.pid == process.pid:
                client = sdk.Client.connect_local(instance=record.instance,
                                                  timeout=1.0)
                check_session(client)
                return client
        time.sleep(0.05)
    raise RuntimeError('Could not discover the Corda daemon')


def volume_parameter(client):
    parameters = [p for page in client.parameters('instrument')
                  for p in page.items]
    if len(parameters) != 1:
        raise ValueError('Expected a single volume parameter')
    param = parameters[0]
    if ((param.input, param.key) != ('level', 'gain') or not param.writable
            or param.minimum != 0 or param.maximum != 4):
        raise ValueError('Expected a writable performance gain')
    return param


def check_session(client):
    queues = {q.id: q for page in client.queues() for q in page.items}
    if client.session().id != 'corda' or set(queues) != {'midi', 'level'}:
        raise ValueError('Expected a dedicated Corda performance session')
    q = queues['midi']
    if ((q.graph, q.input) != ('instrument', 'midi')
            or q.native_indices or not q.midi_writable or q.parameter
            or not q.cancel_supported):
        raise ValueError('Corda needs a dedicated writable MIDI queue')
    level = queues['level']
    if ((level.graph, level.input) != ('instrument', 'level')
            or not level.parameter or level.midi):
        raise ValueError('Expected a separate level queue')
    modules = {m.id: m for page in client.modules('instrument')
               for m in page.items}
    if (set(modules) != {'player', 'volume', 'limiter'}
            or not modules['player'].panic_supported):
        raise ValueError('Expected a protected Corda player')
    volume_parameter(client)


def valid_message(data):
    if (not isinstance(data, list) or len(data) != 3
            or any(type(x) is not int for x in data)):
        return False
    status, key, value = data
    return (0 <= value <= 127 and
            ((status in (128, 144) and 21 <= key <= 108)
             or (status == 176 and key in (64, 120, 121, 123))))


class Performance:
    """Serialize a single SDK stream and expire abandoned keyboard leases."""

    def __init__(self, client, bank, terminate, meter=None):
        self.meter = meter
        self.client = client
        self.terminate = terminate
        status = client.status()
        self.info = dict(bank=bank, backend=status.backend,
                         rate=status.sample_rate)
        self.lock = threading.Lock()
        self.owner = None
        self.stream = None
        self.closed = False
        self.stop = threading.Event()
        self.worker = threading.Thread(target=self._watch, daemon=True)
        self.worker.start()

    def _open_stream(self):
        self.stream = self.client.open_stream()
        self._renew_after_idle()

    def _renew_after_idle(self):
        # Status reads do not refresh the command ledger. Rotate well
        # before expiry, even if a key has been held throughout the pause.
        self.renew_at = (time.monotonic()
                         + self.client.capabilities.idle_timeout_ns / 2e9)

    def _watch(self):
        while not self.stop.wait(0.25):
            with self.lock:
                if self.owner and time.monotonic() >= self.deadline:
                    self._release()

    def _reset(self):
        operations = [
            (sdk.Cancel('midi'), lambda: self.client.cancel_state('midi')),
            (sdk.Panic('instrument', 'player'),
             lambda: self.client.panic_state('instrument', 'player')),
        ]
        for command, read in operations:
            result = self.stream.submit(command).outcome
            if not isinstance(result, sdk.Operation):
                raise RuntimeError('Emergency request rejected')
            deadline = time.monotonic() + 1
            while read().completed_id < result.request_id:
                if time.monotonic() >= deadline:
                    raise RuntimeError('Emergency timeout')
                time.sleep(0.005)

    def _release(self):
        self.owner = None
        if self.stream is None:
            return
        try:
            self._reset()
            self.stream.close()
        except (OSError, RuntimeError, ValueError):
            # Never replay an uncertain note on another stream.
            self.closed = True
            self.terminate()
        finally:
            self.stream = None

    def close(self):
        self.stop.set()
        self.worker.join()
        with self.lock:
            self.closed = True
            self._release()

    def request(self, data):
        with self.lock:
            if self.closed:
                raise ValueError('Restart the Corda launcher')
            action = data.get('action')
            if self.owner and time.monotonic() >= self.deadline:
                self._release()
                if self.closed:
                    raise ValueError('Restart the Corda launcher')
            if action == 'connect':
                if self.owner:
                    raise ValueError('Another tab controls this session')
                try:
                    gain = volume_parameter(self.client).requested
                    self._open_stream()
                except (OSError, RuntimeError, ValueError):
                    raise ValueError('Daemon unavailable') from None
                self.owner = secrets.token_hex(16)
                self.sequence = 1
                self.deadline = time.monotonic() + 3
                read_meter(self.meter)  # Discard data from a previous lease.
                self.last_meter = time.monotonic()
                return dict(owner=self.owner, gain=gain,
                            meter=self.meter is not None)
            if not self.owner or data.get('owner') != self.owner:
                raise ValueError('Keyboard disconnected')
            if action == 'meter':
                # Read-only. Do not refresh the lease or consume a sequence.
                now = time.monotonic()
                paused = now - self.last_meter > 0.5
                self.last_meter = now
                levels = read_meter(self.meter)
                return dict(levels=None if paused else levels)
            if action == 'disconnect':
                self._release()
                return {}
            try:
                if (type(data.get('sequence')) is not int
                        or data['sequence'] != self.sequence):
                    raise ValueError('Invalid event sequence')
                self.sequence += 1
                if action == 'panic':
                    self._reset()
                elif action == 'heartbeat':
                    self.client.status()
                    if time.monotonic() >= self.renew_at:
                        self.stream.close()
                        self._open_stream()
                elif action == 'volume':
                    gain = data.get('gain')
                    if type(gain) not in (int, float) or not 0 <= gain <= 4:
                        raise ValueError('Invalid gain')
                    command = sdk.Parameter('instrument', 'level', 'gain',
                                            gain, self.client.arrival())
                    result = self.stream.submit(command).outcome
                    if not isinstance(result, sdk.Queued):
                        raise RuntimeError('Volume admission failed')
                elif action == 'play':
                    messages = data.get('messages')
                    if (not isinstance(messages, list)
                            or not 1 <= len(messages) <= 64
                            or not all(map(valid_message, messages))):
                        raise ValueError('Invalid MIDI batch')
                    for message in messages:
                        command = sdk.Midi('midi', tuple(message),
                                           self.client.arrival())
                        result = self.stream.submit(command).outcome
                        if not isinstance(result, sdk.Queued):
                            raise RuntimeError('MIDI admission failed')
                else:
                    raise ValueError('Unknown action')
                if action != 'heartbeat':
                    self._renew_after_idle()
                self.deadline = time.monotonic() + 3
                return {}
            except (OSError, RuntimeError, ValueError):
                self._release()
                raise ValueError('Control interrupted. Reconnect.') from None
