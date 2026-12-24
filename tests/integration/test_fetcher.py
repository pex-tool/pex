# Copyright 2026 Pex project contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).

from __future__ import absolute_import, print_function

import socket
import struct
import threading
from contextlib import closing, contextmanager
from typing import Optional

import pytest

from pex.compatibility import PY3
from pex.fetcher import URLFetcher
from pex.network_configuration import NetworkConfiguration
from pex.typing import TYPE_CHECKING
from testing import IS_MAC
from testing.pytest_utils import IS_CI

if TYPE_CHECKING:
    from typing import Iterator


def ensure_rst_sent_on_close(connection):
    # type: (socket.socket) -> None

    # This will lead to an ECONNRESET by sending an RST on socket close.
    connection.setsockopt(
        socket.SOL_SOCKET,
        socket.SO_LINGER,
        # Linger on, but linger for 0 seconds:
        # --
        # struct linger {
        #     int l_onoff;    /* linger active */
        #     int l_linger;   /* how many seconds to linger for */
        # }
        struct.pack("ii", 1, 0),
    )


if PY3:
    from urllib.error import URLError
else:
    from urllib2 import URLError

SOCKET_ERROR_TYPES = (socket.error, OSError, URLError)


class Server(object):
    def __init__(
        self,
        connection_errors=0,  # type: int
        transfer_errors=0,  # type: int
    ):
        # type: (...) -> None

        self.connection_errors = connection_errors
        self.connections = 0

        self.transfer_errors = transfer_errors
        self.transfers = 0

        self.server_socket = None  # type: Optional[socket.socket]
        self.listening = threading.Event()

    def start(self):
        # type: () -> str
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind(("localhost", 0))
        listener = threading.Thread(target=self.accept)
        listener.daemon = True
        listener.start()
        host, port = self.server_socket.getsockname()
        self.listening.wait()
        return "http://{host}:{port}".format(host=host, port=port)

    def accept(self):
        # type: () -> None
        while True:
            server_socket = self.server_socket
            if server_socket:
                if not self.listening.is_set():
                    server_socket.listen(0)
                    self.listening.set()

                try:
                    (connection, _) = server_socket.accept()
                except SOCKET_ERROR_TYPES:
                    # We've been `shutdown`; so exit gracefully.
                    return

                with closing(connection):
                    if self.connection_errors > 0:
                        ensure_rst_sent_on_close(connection)
                        self.connection_errors -= 1
                    else:
                        _ = connection.recv(4096)
                        connection.sendall(b"HTTP/1.1 200 OK\r\n")
                        connection.sendall(b"Content-Length: 12\r\n")
                        connection.sendall(b"\r\n")
                        connection.sendall(b"Hello")
                        if self.transfer_errors > 0:
                            ensure_rst_sent_on_close(connection)
                            self.transfer_errors -= 1
                        else:
                            connection.sendall(b" World!")

    def shutdown(self):
        if self.server_socket and self.listening:
            self.listening.clear()
            self.server_socket.shutdown(socket.SHUT_RDWR)
            self.server_socket.close()
            self.server_socket = None


@contextmanager
def start_server(
    connection_errors=0,  # type: int
    transfer_errors=0,  # type: int
):
    # type: (...) -> Iterator[str]
    server = Server(connection_errors=connection_errors, transfer_errors=transfer_errors)
    try:
        yield server.start()
    finally:
        server.shutdown()


def fetcher(retries=0):
    # type: (int) -> URLFetcher
    return URLFetcher(network_configuration=NetworkConfiguration(retries=retries, timeout=1))


CI_skip_mac = pytest.mark.xfail(
    IS_CI and IS_MAC,
    reason=(
        "The Server fails to start, at least on the macos-15 CI runners, and since this "
        "is not a multi-platform test, just checking on Linux is not ideal but good enough."
    ),
)


@CI_skip_mac
def test_connection_failure_retry():
    # type: () -> None

    with start_server(connection_errors=1) as url:
        with pytest.raises(SOCKET_ERROR_TYPES):
            with fetcher().get_body_stream(url) as _:
                assert False, "Expected an error connecting to {url}.".format(url=url)

    with start_server(connection_errors=2) as url:  # type: ignore[unreachable]
        with pytest.raises(SOCKET_ERROR_TYPES):
            with fetcher(retries=1).get_body_stream(url) as _:
                assert False, "Expected an error connecting to {url}.".format(url=url)

    with start_server(connection_errors=2) as url:
        with fetcher(retries=2).get_body_stream(url) as fp:
            assert b"Hello World!" == fp.read()


@CI_skip_mac
def test_transfer_failure_retry():
    # type: () -> None

    with start_server() as url:
        with fetcher().get_body_stream(url) as fp:
            assert b"Hello World!" == fp.read()

    with start_server(transfer_errors=1) as url:
        with fetcher().get_body_stream(url) as fp:
            assert b"Hello" == fp.read(5)
            with pytest.raises(SOCKET_ERROR_TYPES):
                fp.read()
                assert False, "Expected an error reading full response from {url}.".format(url=url)

    with start_server(transfer_errors=1) as url:  # type: ignore[unreachable]
        # N.B.: Only connection errors are re-tried; so we should still error in the same way.
        with fetcher(retries=1).get_body_stream(url) as fp:
            assert b"Hello" == fp.read(5)
            with pytest.raises(SOCKET_ERROR_TYPES):
                fp.read()
                assert False, "Expected an error reading full response from {url}.".format(url=url)

    with start_server(connection_errors=1, transfer_errors=1) as url:
        with fetcher(retries=1).get_body_stream(url) as fp:
            assert b"Hello" == fp.read(5)
            with pytest.raises(SOCKET_ERROR_TYPES):
                fp.read()
                assert False, "Expected an error reading full response from {url}.".format(url=url)
