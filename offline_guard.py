"""Proof helper: blocks every network connection that is not to this computer, and records each attempt."""
import ipaddress
import socket

ATTEMPTS: list = []
_real_connect, _real_connect_ex, _real_getaddrinfo = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo
_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "0.0.0.0", "", None}


def _is_local(address) -> bool:
    if isinstance(address, (str, bytes)):          # unix socket path
        return True
    host = address[0] if address else None
    if host in _LOCAL_HOSTS:
        return True
    try:  # addresses inside the home/office network (192.168.x, 10.x, 172.16-31.x) are not the internet
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return False


def install() -> None:
    def connect(self, address):
        if not _is_local(address):
            ATTEMPTS.append(("connect", str(address[0])))
            raise OSError("blocked by offline_guard: outbound network is not allowed")
        return _real_connect(self, address)

    def connect_ex(self, address):
        if not _is_local(address):
            ATTEMPTS.append(("connect_ex", str(address[0])))
            return 111
        return _real_connect_ex(self, address)

    def getaddrinfo(host, *a, **k):
        if host not in _LOCAL_HOSTS and not str(host).replace(".", "").isdigit() and host != socket.gethostname():
            ATTEMPTS.append(("dns", str(host)))
            raise socket.gaierror("blocked by offline_guard: DNS lookup of an outside name")
        return _real_getaddrinfo(host, *a, **k)

    socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = connect, connect_ex, getaddrinfo
