#!/usr/bin/env python3
"""Optional offline Go 1.27.5 peer checks for the Blood HTTP client policy."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
GO = os.environ.get("GO", "go")
BLOOD = os.environ.get("BLOOD", "blood")
ENV = dict(os.environ, GOTOOLCHAIN="local", GOENV="off", GOPROXY="off",
           GOSUMDB="off", GO111MODULE="off", CGO_ENABLED="0", GOTELEMETRY="off")
version = subprocess.check_output([GO, "version"], env=ENV, text=True)
if "go1.27.5 " not in version:
    raise SystemExit("Go 1.27.5 is required for this optional comparison")

with tempfile.TemporaryDirectory(prefix="blood-http-ext-ht07-") as tmp:
    root = Path(tmp)
    peer = root / "peer"
    subprocess.run([GO, "build", "-o", str(peer), str(ROOT / "tests/ht07_peer.go")],
                   env=ENV, check=True, timeout=180)
    subprocess.run([str(peer), "self"], env=ENV, check=True, timeout=30)
    server = subprocess.Popen([str(peer), "serve"], stdout=subprocess.PIPE, text=True, env=ENV)
    try:
        addresses = json.loads(server.stdout.readline())
        a, b = addresses["a"], addresses["b"]
        pa, pb = a.rsplit(":", 1)[1], b.rsplit(":", 1)[1]
        shutil.copytree(ROOT / "packages/http_ext", root / "packages/http_ext")
        consumer = root / "consumer"
        consumer.mkdir()
        (root / "workspace.blood").write_text(
            'Workspace { members: ["packages/http_ext", "consumer"], toolchain: "0.0.25" }\n')
        (consumer / "package.blood").write_text(
            'Package { name: "ht07_consumer", ffi: Ffi {}, deps: ['
            'Dep { name: "blood_http_ext", source: .Path { path: "../packages/http_ext" }, allow_ffi: true } ] }\n')
        source = (ROOT / "tests/ht07_consumer.blood").read_text()
        for key, value in {"PORT_A": pa, "PORT_B": pb, "AUTH_A": a, "AUTH_B": b}.items():
            source = source.replace(key, value)
        (consumer / "main.blood").write_text(source)
        env = dict(ENV, BLOOD_THREADS="4")
        subprocess.run([BLOOD, "test", "ht07_consumer", "--engine", "native", "--release",
                        "--guard=underflow"], cwd=root, env=env, check=True, timeout=120)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline = time.monotonic() + 5
        while True:
            with opener.open("http://" + a + "/cancel-count", timeout=2) as response:
                count = int(response.read())
            if count >= 1:
                break
            if time.monotonic() >= deadline:
                raise AssertionError("Blood did not close the cancelled body connection")
            time.sleep(0.02)
        print("PASS Blood/Go HT-07 policy, trailer, cancellation and partial-write comparison")
    finally:
        server.terminate()
        server.wait(timeout=5)
