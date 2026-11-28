"""Testa o próprio bloqueio de rede do conftest: DNS e conexão para fora falham, o loopback passa (pulado com RUN_REAL_LLM_TESTS=1)."""

import os
import socket

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_REAL_LLM_TESTS") == "1", reason="network allowed")


def test_dns_for_external_host_is_blocked():
    """Garante que uma consulta de DNS a um host de fora levanta ConnectionRefusedError."""
    with pytest.raises(ConnectionRefusedError):
        socket.getaddrinfo("example.org", 443)


def test_connect_to_external_ip_is_blocked():
    """Garante que conectar um socket a um IP de fora levanta ConnectionRefusedError."""
    sock = socket.socket()
    try:
        with pytest.raises(ConnectionRefusedError):
            # TEST-NET-1: faixa reservada para documentação, nunca roteada.
            sock.connect(("192.0.2.1", 443))
    finally:
        sock.close()


def test_loopback_is_allowed():
    """Garante que a consulta a localhost continua permitida."""
    assert socket.getaddrinfo("localhost", 80)
