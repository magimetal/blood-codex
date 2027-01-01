"""Run the native Codex probes with provisioned OpenSSL and private TLS fixtures."""

import ctypes
import json
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def run(*args, **kwargs):
    subprocess.run(args, cwd=ROOT, check=True, timeout=30, **kwargs)


def certificate_progress(output):
    # TimeoutExpired can carry bytes even in text mode. Only show progress lines,
    # not diagnostics that can contain absolute paths or OpenSSL configuration.
    if isinstance(output, bytes):
        output = output.decode("utf-8", errors="replace")
    lines = (output or "").splitlines()
    progress = "\n".join(line for line in lines if re.fullmatch(r"[.+*\-]+", line))
    return progress[-512:] or "(no safe OpenSSL progress output)"


def certificate_errors(stderr):
    # OpenSSL error-stack lines may include private paths; retain only numeric codes.
    codes = re.findall(r"(?m)^(?:[0-9a-fA-F]+:)?error:([0-9a-fA-F]{8}):", stderr or "")
    if codes:
        return "OpenSSL error codes: " + ", ".join(codes[-4:])
    return "No standard OpenSSL error code in stderr."


def certificate(prefix, tmp, name):
    cert, key = tmp / f"{name}.pem", tmp / f"{name}.key"
    try:
        run(prefix / "bin/openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-subj", f"/CN={name}", "-addext", f"subjectAltName=DNS:{name}",
            "-days", "1", "-out", cert, "-keyout", key, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, text=True, errors="replace")
    except subprocess.TimeoutExpired as error:
        raise SystemExit(f"OpenSSL certificate creation timed out after 30 seconds for {name}:\n"
                         f"{certificate_progress(error.stderr)}") from None
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"OpenSSL certificate creation failed for {name} (exit {error.returncode}):\n"
                         f"{certificate_errors(error.stderr)}\n"
                         f"{certificate_progress(error.stderr)}") from None
    return cert, key


def verify(probe, context, label, host, roots, result):
    # A socket pair exercises real TLS without binding a port or resolving a name.
    left, right = socket.socketpair()
    with left, right:
        fd = right.fileno()
        with subprocess.Popen([str(probe), str(fd), host, str(roots), str(result)], pass_fds=(fd,)) as client:
            right.close()
            left.settimeout(5)
            try:
                if result:
                    with context.wrap_socket(left, server_side=True) as tls:
                        if result == 1:
                            tls.sendall(b"X")
            except ssl.SSLError:
                if result == 1:
                    raise
            finally:
                try:
                    status = client.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    client.kill()
                    client.wait()
                    raise
        if status:
            raise SystemExit(f"{label}: TLS probe exited {status}")
    print(f"PASS: {label}", flush=True)


def probe_native_close(test_name, label):
    with tempfile.TemporaryDirectory(prefix="codex-native-close-") as directory:
        tmp = Path(directory)
        marker = tmp / "closed"
        # Isolate the build cache and bake in the marker path. A stale object
        # could only write its old marker, not the one this run checks.
        env = {**os.environ, "BLOOD_CC": str(ROOT / "tests/count-tls-close-cc"),
               "BLOOD_DB": str(tmp / "store"), "BLOOD_OBJ_CACHE": "0", "BLOOD_NO_VERDICT_CACHE": "1",
               "CODEX_TLS_CLOSE_MARKER": json.dumps(str(marker), ensure_ascii=False)}
        subprocess.run(["blood", "test", ".", "--offline", "-k", test_name],
                       cwd=ROOT, env=env, check=True, timeout=150)
        if not marker.is_file():
            raise SystemExit(f"{label}: native close counter did not write its marker")
        if marker.read_bytes() != b"closed\n":
            raise SystemExit(f"{label}: invalid native close marker")
    print(f"PASS: {label} closes the socket once", flush=True)


def main():
    prefix = Path(os.environ.get("OPENSSL_PREFIX") or subprocess.check_output(
        ["brew", "--prefix", "openssl"], text=True).strip())
    with tempfile.TemporaryDirectory(prefix="codex-openssl-") as directory:
        tmp = Path(directory)
        probe = tmp / "secure-probe"
        run("/usr/bin/clang", "-std=c11", "tests/secure-unavailable.c", "-o", probe)
        run(probe)
        print("PASS: unavailable backend stub", flush=True)

        libssl = prefix / "lib/libssl.dylib"
        incompatible = "/usr/lib/libSystem.B.dylib"
        # The incompatible fixture must be loadable, not a second missing-library case.
        ctypes.CDLL(incompatible)
        for label, library in (("installed OpenSSL and missing trust roots", libssl),
                               ("missing dylib", tmp / "missing.dylib"),
                               ("incompatible dylib", incompatible)):
            run("/usr/bin/clang", "-std=c11", f"-I{prefix / 'include'}", f'-DCODEX_SSL_LIBRARY="{library}"',
                "tests/secure-readiness.c", "-o", probe)
            run(probe, libssl)
            print(f"PASS: {label}", flush=True)

        run(ROOT / "scripts/openssl-cc", "-std=c11", "secure.c", "tests/secure-verified.c", "-o", probe)
        cert, key = certificate(prefix, tmp, "localhost")
        wrong, _ = certificate(prefix, tmp, "other.invalid")
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(cert, key)
        verify(probe, server, "verified TLS", "localhost", cert, 1)
        verify(probe, server, "hostname mismatch", "other.invalid", cert, -3)
        verify(probe, server, "untrusted peer", "localhost", wrong, -5)
        verify(probe, server, "missing CA file", "localhost", tmp / "absent.pem", 0)

    probe_native_close("native TLS pool drain closes a stream left open", "Blood TLS pool drain")
    probe_native_close("native TLS adapter rejection releases its known socket once", "Blood TLS adapter rejection")


if __name__ == "__main__":
    main()
