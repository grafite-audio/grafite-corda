"""Run the original test suite through the HTTP handler without sockets."""
import io
import unittest
from http.client import HTTPResponse
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

import corda_app as app
import test_corda


def server(port):
    app.RequestHandler.lab = app.Lab()
    return SimpleNamespace(server_address=('127.0.0.1', 8765),
                           serve_forever=lambda: None, shutdown=lambda: None,
                           server_close=lambda: None)


def dispatch(request):
    body = request.data or b''
    headers = dict(request.header_items())
    headers.setdefault('Host', request.host)
    headers['Content-Length'] = str(len(body))
    lines = [f'{request.get_method()} {request.selector} HTTP/1.0']
    lines.extend(f'{k}: {v}' for k, v in headers.items())
    data = ('\r\n'.join(lines) + '\r\n\r\n').encode() + body
    output = bytearray()
    sock = SimpleNamespace(makefile=lambda *a: io.BytesIO(data),
                           sendall=output.extend)
    target = SimpleNamespace(server_address=('127.0.0.1', 8765))
    app.RequestHandler(sock, ('127.0.0.1', 12345), target)
    response = HTTPResponse(SimpleNamespace(makefile=lambda *a: io.BytesIO(
        output)))
    response.begin()
    if response.status >= 400:
        raise HTTPError(request.full_url, response.status, response.reason,
                        response.headers, response)
    return response


if __name__ == '__main__':
    with patch.object(app, 'create_server', server), patch(
            'urllib.request.urlopen', dispatch):
        unittest.main(module=test_corda, verbosity=2)
