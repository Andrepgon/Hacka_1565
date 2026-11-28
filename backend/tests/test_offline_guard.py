import os
import socket

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_REAL_LLM_TESTS") == "1", reason="network allowed")


def test_dns_for_external_host_is_blocked():
    with pytest.raises(ConnectionRefusedError):
        socket.getaddrinfo("example.org", 443)


def test_connect_to_external_ip_is_blocked():
    sock = socket.socket()
    try:
        with pytest.raises(ConnectionRefusedError):
            sock.connect(("192.0.2.1", 443))  # TEST-NET-1, documentation range
    finally:
        sock.close()


def test_loopback_is_allowed():
    assert socket.getaddrinfo("localhost", 80)
