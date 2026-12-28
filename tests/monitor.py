#!/usr/bin/env python3
"""Build the native monitor and resolved-pool integration consumer locally."""
from pathlib import Path
import os
import shutil
import socket
import socketserver
import subprocess
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
DNS = Path(os.environ.get("DNS", ROOT.parent / "blood-dns-ext")).resolve()
RUNTIME = Path(os.environ.get("RUNTIME", ROOT.parent / "blood-runtime")).resolve()
queries = []
errors = []
stop = threading.Event()


def dns_peer(sock):
    sock.settimeout(0.2)
    while not stop.is_set():
        try:
            data, peer = sock.recvfrom(4096)
        except TimeoutError:
            continue
        try:
            kind = int.from_bytes(data[-4:-2], "big")
            assert kind in (1, 28)
            queries.append(kind)
            last_octet = 1 if queries.count(1) % 2 else 2
            answer = (bytes.fromhex("c00c000100010000001e00047f0000") + bytes([last_octet])) if kind == 1 else b""
            header = data[:2] + bytes.fromhex("8180") + data[4:6] + (b"\x00\x01" if answer else b"\x00\x00") + b"\0\0\0\0"
            sock.sendto(header + data[12:] + answer, peer)
        except Exception as exc:
            errors.append(str(exc))
            return


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        while not stop.is_set():
            data = b""
            while b"\r\n\r\n" not in data and len(data) < 4096:
                try:
                    chunk = self.request.recv(4096)
                except (TimeoutError, ConnectionResetError):
                    return
                if not chunk:
                    return
                data += chunk
            if b"Host: example.test:" not in data:
                errors.append("original authority missing")
                return
            body = b"healthy" if self.server.server_address[0] == "127.0.0.1" else b"changed"
            self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 7\r\n\r\n" + body)


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


with tempfile.TemporaryDirectory() as tmp, socket.socket(type=socket.SOCK_DGRAM) as udp, Server(("127.0.0.1", 0), Handler) as http, Server(("127.0.0.2", http.server_address[1]), Handler) as rotated:
    udp.bind(("127.0.0.1", 0))
    threading.Thread(target=dns_peer, args=(udp,), daemon=True).start()
    threading.Thread(target=http.serve_forever, daemon=True).start()
    threading.Thread(target=rotated.serve_forever, daemon=True).start()
    root = Path(tmp)
    for src, dest in [
        (ROOT / "packages/http_ext", "blood-http-ext/packages/http_ext"),
        (ROOT / "adapters/dns", "blood-http-ext/adapters/dns"),
        (ROOT / "adapters/runtime", "blood-http-ext/adapters/runtime"),
        (DNS / "packages/dns_ext", "blood-dns-ext/packages/dns_ext"),
        (RUNTIME / "packages", "blood-runtime/packages"),
    ]:
        shutil.copytree(src, root / dest)
    paths = ["blood-http-ext/packages/http_ext", "blood-http-ext/adapters/dns", "blood-http-ext/adapters/runtime",
             "blood-dns-ext/packages/dns_ext", "blood-runtime/packages/events", "blood-runtime/packages/resources",
             "blood-runtime/packages/system", "consumer"]
    members = ", ".join('"' + p + '"' for p in paths)
    (root / "workspace.blood").write_text('Workspace { members: [' + members + '], toolchain: "0.0.25" }\n')
    consumer = root / "consumer"
    consumer.mkdir()
    deps = [("blood_http_ext", paths[0]), ("blood_http_ext_dns", paths[1]), ("blood_http_ext_runtime", paths[2]),
            ("blood_dns_ext", paths[3]), ("brt_events", paths[4]), ("brt_resources", paths[5])]
    entries = ", ".join('Dep { name: "' + name + '", source: .Path { path: "../' + path + '" }, allow_ffi: true }' for name, path in deps)
    (consumer / "package.blood").write_text('Package { name: "monitor_consumer", test_caps: [.Random], ffi: Ffi {}, deps: [' + entries + '] }\n')
    source = (ROOT / "tests/monitor_consumer.blood").read_text()
    source = source.replace("DNS_PORT", str(udp.getsockname()[1])).replace("HTTP_PORT", str(http.server_address[1]))
    source = source.replace("AUTHORITY", "example.test:" + str(http.server_address[1]))
    (consumer / "main.blood").write_text(source)
    try:
        for threads, flags in [(1, []), (4, ["--release", "--guard=underflow"])]:
            env = dict(os.environ, BLOOD_THREADS=str(threads))
            subprocess.run([os.environ.get("BLOOD", "blood"), "test", "monitor_consumer", "--engine", "native", *flags],
                           cwd=root, env=env, check=True, timeout=120)
        assert queries.count(1) >= 4 and queries.count(28) >= 4, queries
        assert not errors, errors
    finally:
        stop.set()
        http.shutdown()
        rotated.shutdown()
