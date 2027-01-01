"""One loopback peer for the native adapter tests. Its exit status confirms TCP closure."""

import os
from pathlib import Path
import runpy
import socket
import ssl
import subprocess
import sys
import tempfile


certificate = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                                 "scripts/check-openssl.py"))["certificate"]


def main(mode):
    with tempfile.TemporaryDirectory(prefix="codex-tls-") as tmp, socket.socket() as listener:
        roots = Path(tmp) / "absent.pem"
        if mode != "open-failure":
            prefix = Path(os.environ.get("OPENSSL_PREFIX") or subprocess.check_output(
                ["brew", "--prefix", "openssl"], text=True, timeout=5).strip())
            name = "other.invalid" if mode == "wrong-name" else "localhost"
            cert, key = certificate(prefix, Path(tmp), name)
            roots = certificate(prefix, Path(tmp), "other.invalid")[0] if mode == "untrusted" else cert
            server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server.load_cert_chain(cert, key)
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        if port == 1455:
            raise SystemExit("TLS fixture received the reserved port")
        listener.listen(1)
        listener.settimeout(8)
        print(port, roots, sep="\n", flush=True)
        peer, _ = listener.accept()
        with peer:
            peer.settimeout(6)
            if mode == "open-failure":
                if peer.recv(1) != b"X" or peer.recv(1) != b"":
                    raise SystemExit("Expected a marker before the caller closed the socket")
                return
            # Keep the TCP socket to check for EOF even after a TLS alert.
            with peer.dup() as transport:
                transport.settimeout(4)
                try:
                    with server.wrap_socket(transport, server_side=True):
                        if mode != "verified":
                            raise SystemExit("The client accepted an invalid peer")
                except (ssl.SSLError, ConnectionResetError):
                    # Rejection can close with unread TLS records and reset the TCP socket.
                    if mode not in ("wrong-name", "untrusted"):
                        raise
            try:
                while peer.recv(4096):
                    pass
            except ConnectionResetError:
                # The client may close with unread TLS records still queued.
                pass


if __name__ == "__main__":
    main(sys.argv[1])
