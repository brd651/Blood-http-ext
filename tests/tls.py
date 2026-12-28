"""Join local checkouts with the existing Blood-TLS provider and an isolated DNS peer."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading

HTTP = Path(__file__).resolve().parents[1]
ROOT = Path(os.getenv("LIBRARIES", HTTP.parent)).resolve()
if not os.getenv("BLOOD_TLS"):
    raise SystemExit("Set BLOOD_TLS to the existing native TLS workspace with pkg/tls/io")
TLS = Path(os.environ["BLOOD_TLS"]).resolve()
parts = [
    "blood-http-ext/packages/http_ext", "blood-http-ext/adapters/dns", "blood-http-ext/adapters/tls",
    "blood-http-ext/integration/consumer", "blood-runtime/packages/resources",
    "blood-runtime/packages/system", "blood-dns-ext/packages/dns_ext",
    "blood-crypto-ext/packages/crypto_ext", "blood-capture-ext/packages/capture_ext",
    "blood-compression-ext/packages/compression_ext", "blood-compression-ext/adapters/index",
    "blood-storage-ext/packages/storage_ext", "blood-storage-ext/adapters/runtime",
    "blood-runtime/packages/blocking", "blood-runtime/packages/asyncio",
]
errors = []
queries = []
stop = threading.Event()


# Fingerprint the native Milestone 3 provider and its verification dependency.
PROVIDER = "646577ad43a9909bd016de3709aa157b3776d5eb07371279f5dafeb293720171"


def provider_digest(provider):
    digest = hashlib.sha256()
    for pkg in ("pkg/tls", "pkg/verify"):
        for file in sorted((provider / pkg).rglob("*.blood")):
            digest.update(file.relative_to(provider).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def peer(sock):
    sock.settimeout(.2)
    while not stop.is_set():
        try:
            data, addr = sock.recvfrom(4096)
        except TimeoutError:
            continue
        try:
            assert data[12:-4] == b"\x07archive\x04test\0"
            kind = int.from_bytes(data[-4:-2], "big")
            assert kind in (1, 28)
            queries.append(kind)
            answer = bytes.fromhex("c00c000100010000001e00047f000001") if kind == 1 else b""
            header = data[:2] + b"\x81\x80\0\1" + (b"\0\1" if answer else b"\0\0") + bytes(4)
            sock.sendto(header + data[12:] + answer, addr)
        except Exception as exc:
            errors.append(repr(exc))
            return


def stage(folder, port):
    for path in parts:
        repo, relative = path.split("/", 1)
        origin = HTTP if repo == "blood-http-ext" else ROOT / repo
        shutil.copytree(origin / relative, folder / path, ignore=shutil.ignore_patterns(".work", ".blood"))
    for path in ("pkg/tls", "pkg/verify"):
        shutil.copytree(TLS / path, folder / path, ignore=shutil.ignore_patterns(".work", ".blood"))
    if provider_digest(folder) != PROVIDER:
        raise SystemExit("Expected the pinned native TLS Milestone 3 source set")
    members = parts + ["pkg/tls", "pkg/tls/io", "pkg/verify"]
    shutil.copyfile(ROOT / "blood-compression-ext/package.lock", folder / "package.lock")
    (folder / "workspace.blood").write_text(
        'Workspace { members: ' + json.dumps(members) + ', toolchain: "0.0.25" }\n')
    (folder / "blood-http-ext/integration/consumer/peer.blood").write_text(
        f'namespace blood_ext_integration\npriv const LOCAL_DNS_PORT: u16 = {port}\n')


with tempfile.TemporaryDirectory() as tmp, socket.socket(type=socket.SOCK_DGRAM) as dns:
    dns.bind(("127.0.0.1", 0))
    folder = Path(tmp)
    stage(folder, dns.getsockname()[1])
    worker = threading.Thread(target=peer, args=(dns,), daemon=True)
    worker.start()
    try:
        for threads, flags in [(1, []), (4, ["--release", "--guard=underflow"])]:
            before = len(queries)
            env = dict(os.environ, BLOOD_OFFLINE="1", BLOOD_THREADS=str(threads),
                       BLOOD_NO_VERDICT_CACHE="1", BLOOD_TOOLCHAIN="0.0.25")
            subprocess.run([env.get("BLOOD", "blood"), "test", "blood_ext_integration",
                            "--engine", "native", *flags], cwd=folder, env=env, check=True, timeout=420)
            subprocess.run([env.get("BLOOD", "blood"), "test", "blood_http_ext_tls",
                            "--engine", "native", *flags], cwd=folder, env=env, check=True, timeout=420)
            assert not errors, errors
            assert queries[before:].count(1) >= 12 and queries[before:].count(28) >= 12, queries
    finally:
        stop.set()
        worker.join()
    print("Verified the six-package consumer against native TLS and local DNS")
