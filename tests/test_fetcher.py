# Copyright 2022 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import print_function

import socket
from io import BytesIO
from threading import Thread

import pytest

from pex.compatibility import PY2, HTTPError
from pex.fetcher import URLFetcher
from pex.fetcher import url as fetcher_url
from pex.network_configuration import NetworkConfiguration
from pex.typing import TYPE_CHECKING
from pex.version import __version__

if PY2:
    from BaseHTTPServer import BaseHTTPRequestHandler
    from SocketServer import TCPServer
else:
    from http.server import BaseHTTPRequestHandler
    from socketserver import TCPServer

if TYPE_CHECKING:
    from typing import Tuple

    from _pytest.monkeypatch import MonkeyPatch

try:
    from unittest.mock import Mock, call  # type: ignore[import]
except ImportError:
    from mock import Mock, call  # type: ignore[import]


URL = "http://example.test/"


@pytest.fixture
def server_address():
    class GETRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = self.headers["User-Agent"].encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = TCPServer(("127.0.0.1", 0), GETRequestHandler)
    host, port = server.server_address

    server_thread = Thread(target=server.serve_forever)
    server_thread.daemon = True
    server_thread.start()
    try:
        yield host, port
    finally:
        server.shutdown()
        server_thread.join()


def test_user_agent(server_address):
    # type: (Tuple[str, int]) -> None

    host, port = server_address
    url = "http://{host}:{port}".format(host=host, port=port)
    url_fetcher = URLFetcher()
    with url_fetcher.get_body_stream(url) as fp:
        assert "pex/{version}".format(version=__version__) == fp.read().decode("utf-8")


@pytest.fixture
def opener_and_sleep(monkeypatch):
    # type: (MonkeyPatch) -> Tuple[Mock, Mock]
    opener = Mock()
    sleep = Mock()
    monkeypatch.setattr(fetcher_url, "build_opener", Mock(return_value=opener))
    monkeypatch.setattr(fetcher_url.time, "sleep", sleep)
    return opener, sleep


@pytest.mark.parametrize("status", [408, 500, 503, 504])
def test_retry_open(opener_and_sleep, status):
    # type: (Tuple[Mock, Mock], int) -> None
    opener, sleep = opener_and_sleep
    error_body = BytesIO(b"retry")
    response_body = BytesIO(b"success")
    response = Mock(wraps=response_body)
    opener.open.side_effect = [
        HTTPError(URL, status, "retry", {}, error_body),
        socket.error("connection failed"),
        response,
    ]

    def check_discarded_body(delay):
        # type: (float) -> None
        assert error_body.closed

    sleep.side_effect = check_discarded_body
    fetcher = URLFetcher(NetworkConfiguration(retries=2), netrc_file=None)
    with fetcher.get_body_stream(URL) as fp:
        assert fp is response
        assert fp.read() == b"success"
        assert not response_body.closed

    assert opener.open.call_count == 3
    assert sleep.call_args_list == [call(0.1), call(0.2)]
    response.close.assert_called_once_with()
    assert response_body.closed


@pytest.mark.parametrize(
    "status,retries,expected_delays", [(404, 2, ()), (503, 0, ()), (503, 1, (0.1,))]
)
def test_terminal_open_error(opener_and_sleep, status, retries, expected_delays):
    # type: (Tuple[Mock, Mock], int, int, Tuple[float, ...]) -> None
    opener, sleep = opener_and_sleep
    error = HTTPError(URL, status, "terminal error", {}, BytesIO(b"details"))
    failures = [socket.error("connection failed"), error] if expected_delays else [error]
    opener.open.side_effect = failures
    fetcher = URLFetcher(NetworkConfiguration(retries=retries), netrc_file=None)

    try:
        with pytest.raises(HTTPError) as exc_info:
            with fetcher.get_body_stream(URL):
                pytest.fail("The opener did not return a response")

        assert exc_info.value is error
        assert error.read() == b"details"
        assert opener.open.call_count == len(failures)
        assert sleep.call_args_list == [call(delay) for delay in expected_delays]
    finally:
        error.close()


@pytest.mark.parametrize("operation", ["read", "write", "close"])
def test_error_after_open(opener_and_sleep, operation):
    # type: (Tuple[Mock, Mock], str) -> None
    opener, sleep = opener_and_sleep
    response = Mock(spec=BytesIO)
    opener.open.return_value = response
    error = socket.timeout("read timed out") if operation == "read" else IOError(operation)
    if operation != "write":
        getattr(response, operation).side_effect = error
    fetcher = URLFetcher(NetworkConfiguration(retries=2), netrc_file=None)

    with pytest.raises(type(error)) as exc_info:
        with fetcher.get_body_stream(URL) as fp:
            if operation == "read":
                fp.read()
            elif operation == "write":
                raise error

    assert exc_info.value is error
    response.close.assert_called_once_with()
    assert opener.open.call_count == 1
    assert sleep.call_args_list == []
