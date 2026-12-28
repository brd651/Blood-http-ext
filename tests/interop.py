#!/usr/bin/env python3
"""Independent local peer. Only test inputs and programs use Python."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BLOOD = os.environ.get("BLOOD", "blood")


def run_fixtures(source, name):
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        shutil.copyfile(ROOT / "workspace.blood", project / "workspace.blood")
        for directory in ("packages", "examples"):
            shutil.copytree(ROOT / directory, project / directory)
        package, = (project / "packages").iterdir()
        (package / "independent_tests.blood").write_text("namespace " + name + "\n\n" + source)
        subprocess.run([BLOOD, "test", name, "--engine", "native", "--release", "--guard=underflow"],
                       cwd=project, check=True, timeout=180)

import http.client
import socket
import threading
import time

inbound = socket.socket()
inbound.bind(("127.0.0.1", 0))
inbound.listen(1)
inbound.settimeout(120)
client_port = inbound.getsockname()[1]
with socket.socket() as reserved:
    reserved.bind(("127.0.0.1", 0))
    server_port = reserved.getsockname()[1]

source = r'''
priv fn check_content(data: [u8]) -> bool {
 for byte in data { if byte != 90 { return false } }
 true
}
priv fn cancel(data: [u8]) -> bool { data.len() == 0 }

priv fn respond_200(method: [u8], path: [u8]) -> u64 {
 if std.bytes.eq(method,b"GET") && std.bytes.eq(path,b"/ok") { 200 } else { 404 }
}

test "interoperate with independent HTTP client and server" {
 provide { Linux, std.Unsafe } {
  let wire = [0u8;4096]
  let body = [0u8;7]
  let pool = OriginPool.new(b"localhost:CLIENT_PORT",1,30000000000)?
  defer OriginPool.close(move pool)
  pool.update([Address.V4 { ip: 0x7f000001, port: CLIENT_PORT }],std.perf.now_ns()+60000000000,1)?
  let progress = RequestProgress { delivery: .NotSent, sent: 0 }
  let request = b"GET /ok HTTP/1.1\r\nHost: localhost:CLIENT_PORT\r\n\r\n"
  for _ in 0..2 {
   let (_,n) = pool.exchange(request,mut wire,mut body,false,std.perf.now_ns()+5000000000,mut progress)?
   assert n == 7 && std.bytes.eq(body[0..n],b"checked")
  }
  let deadline = std.perf.now_ns()+20000000000
  let checked = pool.acquire(deadline)?
  let socket = pool.detach(move checked)
  defer { let _ = try close(move socket) }
  let scratch = [0u8;65536]
  let buffer = [0u8;65536]
  write_all(socket,request,deadline)?
  let (head,_,start,end) = read_response_head(socket,mut buffer,false,false,deadline)?
  let (total,left) = stream_body(socket,head.framing,mut buffer,start,end,mut scratch,67108864,deadline,check_content)?
  assert total == 67108864 && left == 0
  write_all(socket,request,deadline)?
  let (h,_,a,b) = read_response_head(socket,mut buffer,false,false,deadline)?
  assert (try stream_body(socket,h.framing,mut buffer,a,b,mut scratch,32,deadline,cancel)) is .Err(.Closed)
  let listener = listen(.V4 { ip: 0x7f000001, port: SERVER_PORT },4)?
  defer { let _ = try close(move listener) }
  let gate = ServerGate.new(1)?
  let response = [0u8;4096]
  serve_one(mut gate,listener,mut wire,mut body,mut response,b"checked",2,5000000000,
            std.perf.now_ns()+5000000000,respond_200)?
  gate.shutdown()
  assert gate.drained()
 }
}
'''.replace('CLIENT_PORT', str(client_port)).replace('SERVER_PORT', str(server_port))


def loopback():
    conn, _ = inbound.accept()
    with conn:
        conn.settimeout(6)
        with conn.makefile('rb') as stream:
            for i in range(2):
                assert stream.readline(1024) == b"GET /ok HTTP/1.1\r\n"
                assert stream.readline(1024) == f"Host: localhost:{client_port}\r\n".encode()
                assert stream.readline(1024) == b"\r\n"
                conn.sendall(b"HTTP/1.1 103 Early Hints\r\n\r\n")
                conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n")
                for chunk in (b"3\r\nche", b"\r\n4\r\ncked\r\n", b"0\r\n\r\n"):
                    conn.sendall(chunk)
                    time.sleep(.002)
            for length in (67108864, 32):
                assert stream.readline(1024) == b"GET /ok HTTP/1.1\r\n"
                assert stream.readline(1024) == f"Host: localhost:{client_port}\r\n".encode()
                assert stream.readline(1024) == b"\r\n"
                conn.sendall(f"HTTP/1.1 200 OK\r\nContent-Length: {length}\r\n\r\n".encode())
                block = b"Z" * min(length, 65536)
                for _ in range(length // len(block)):
                    conn.sendall(block)
    client = http.client.HTTPConnection("127.0.0.1", server_port, timeout=5)
    until = time.monotonic() + 4
    try:
        while True:
            try:
                client.connect()
                break
            except ConnectionRefusedError:
                if time.monotonic() > until:
                    raise
                time.sleep(.005)
        for _ in range(2):
            client.request("GET", "/ok")
            reply = client.getresponse()
            assert reply.status == 200 and reply.read() == b"checked"
    finally:
        client.close()
    done.set()


done = threading.Event()
peer = threading.Thread(target=loopback, daemon=True)
peer.start()
try:
    run_fixtures(source, "blood_http_ext")
    if not done.wait(6):
        raise SystemExit("Independent HTTP peer did not complete")
finally:
    inbound.close()
print("PASS pooled and persistent requests, interim headers, exact-fit chunks, 64 MiB streaming, cancellation and independent local client")
