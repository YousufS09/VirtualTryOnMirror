"""Network guard for the B-2 spike.

Import this module before anything else. It blocks every outbound socket
connection that is not to loopback, so that no library (for example Anny's
`download_noncommercial_data`, which fetches non-commercial SMPL/SMPL-X
interoperability data) can download anything at run time. It also points
Anny's cache at a project-local folder instead of ~/.cache/anny.
"""
from __future__ import annotations

import os
import pathlib
import socket

SPIKE_DIR = pathlib.Path(__file__).resolve().parent
os.environ.setdefault("ANNY_CACHE_DIR", str(SPIKE_DIR / "models" / "anny-cache"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")

_LOOPBACK = {"127.0.0.1", "::1", "localhost"}
_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_real_create_connection = socket.create_connection
_real_getaddrinfo = socket.getaddrinfo


class NetworkBlocked(RuntimeError):
    """Raised when spike code (or a library) tries to reach the network."""


def _host_of(address) -> str:
    if isinstance(address, tuple) and address:
        return str(address[0])
    return str(address)


def _check(address) -> None:
    host = _host_of(address)
    if host not in _LOOPBACK:
        raise NetworkBlocked(f"B-2 netguard: outbound connection to {host!r} blocked")


def _connect(self, address):
    _check(address)
    return _real_connect(self, address)


def _connect_ex(self, address):
    _check(address)
    return _real_connect_ex(self, address)


def _create_connection(address, *args, **kwargs):
    _check(address)
    return _real_create_connection(address, *args, **kwargs)


def _getaddrinfo(host, *args, **kwargs):
    if host is not None and str(host) not in _LOOPBACK:
        raise NetworkBlocked(f"B-2 netguard: DNS lookup of {host!r} blocked")
    return _real_getaddrinfo(host, *args, **kwargs)


socket.socket.connect = _connect
socket.socket.connect_ex = _connect_ex
socket.create_connection = _create_connection
socket.getaddrinfo = _getaddrinfo

ACTIVE = True
