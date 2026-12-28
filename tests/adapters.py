#!/usr/bin/env python3
"""Build a consumer of three adjacent repositories against localhost peers."""
from pathlib import Path
import os
import shutil
import socket
import subprocess
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
DNS = Path(os.environ.get("DNS", ROOT.parent / "blood-dns-ext")).resolve()
RUNTIME = Path(os.environ.get("RUNTIME", ROOT.parent / "blood-runtime")).resolve()
PARTS = {
    "blood-http-ext/packages/http_ext": ROOT / "packages/http_ext",
    "blood-http-ext/adapters/dns": ROOT / "adapters/dns",
    "blood-dns-ext/packages/dns_ext": DNS / "packages/dns_ext",
    "blood-dns-ext/adapters/runtime": DNS / "adapters/runtime",
    "blood-runtime/packages/events": RUNTIME / "packages/events",
}
NAMES = ["blood_http_ext", "blood_http_ext_dns", "blood_dns_ext", "blood_dns_ext_runtime", "brt_events"]

program = r'''namespace example_bridge
test "epoll UDP discovery then resolve and exchange HTTP under one deadline" {
 provide { std.sys.Random.Live, blood_dns_ext.Linux, blood_http_ext.Linux, brt_events.Native, std.Unsafe } {
  let until = std.perf.now_ns()+5000000000
  let server = blood_dns_ext.Server.V4 { ip: 0x7f000001, port: DNS_PORT }
  let name = blood_dns_ext.Name.parse(b"example.test")?
  let session = blood_dns_ext.Session.start(server,name,.A,until)?
  defer blood_dns_ext.Session.close(move session)
  let poller = brt_events.Poller.new(1)?
  defer brt_events.Poller.close(move poller)
  let watch = blood_dns_ext_runtime.attach(mut poller,session)?
  let events: Vec<brt_events.Event> = []
  assert poller.poll(3000,mut events)? == 1
  let .Some(answer) = watch.receive(events[0],session)? else { assert false; return }
  assert answer.get(0) is .Some(.V4 { addr: 0x7f000001 })
  watch.detach(mut poller)?
  let resolver = blood_dns_ext.Resolver.new([server],1,2000000000)?
  let targets = blood_http_ext_dns.destinations(mut resolver,b"example.test",HTTP_PORT,.A,until)?
  assert targets.ttl == 30 && targets.addresses.len() == 1
  let pool = blood_http_ext.OriginPool.new(b"example.test:HTTP_PORT",1,30000000000)?
  defer blood_http_ext.OriginPool.close(move pool)
  pool.update(targets.addresses.view_of(),until,1)?
  let progress = blood_http_ext.RequestProgress { delivery: .NotSent, sent: 0 }
  let wire = [0u8;1024]
  let body = [0u8;64]
  let request = b"GET /hello HTTP/1.1\r\nHost: example.test:HTTP_PORT\r\n\r\n"
  let (_,n) = pool.exchange(request,mut wire,mut body,false,until,mut progress)?
  assert std.bytes.eq(body[0..n],b"resolved")
 }
}
'''


def respond(udp, tcp):
    for _ in range(2):
        buf, address = udp.recvfrom(1024)
        assert buf[12:] == b"\x07example\x04test\0\x00\x01\x00\x01"
        udp.sendto(buf[:2] + bytes.fromhex("81800001000100000000") + buf[12:] +
                   bytes.fromhex("c00c000100010000001e00047f000001"), address)
    client, _ = tcp.accept()
    with client:
        client.settimeout(6)
        with client.makefile("rb") as stream:
            assert stream.readline(1024) == b"GET /hello HTTP/1.1\r\n"
            assert stream.readline(1024) == f"Host: example.test:{tcp.getsockname()[1]}\r\n".encode()
            assert stream.readline(1024) == b"\r\n"
        client.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 8\r\nConnection: close\r\n\r\nresolved")
    done.set()


with tempfile.TemporaryDirectory() as tmp, socket.socket(type=socket.SOCK_DGRAM) as dns, socket.socket() as http:
    done = threading.Event()
    for sock in (dns, http):
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(90)
    http.listen(1)
    threading.Thread(target=respond, args=(dns, http), daemon=True).start()
    directory = Path(tmp)
    for path, src in PARTS.items():
        shutil.copytree(src, directory / path)
    entries = ", ".join(f'"{s}"' for s in [*PARTS, "consumer"])
    (directory / "workspace.blood").write_text('Workspace { members: [' + entries + '], toolchain: "0.0.25" }\n')
    consumer = directory / "consumer"
    consumer.mkdir()
    deps = ",\n".join('Dep { name: "' + name + '", source: .Path { path: "../' + path + '" }, allow_ffi: true }'
                       for name, path in zip(NAMES, PARTS))
    (consumer / "package.blood").write_text('Package { name: "example_bridge", test_caps: [.Random], ffi: Ffi {}, deps: [\n' + deps + '\n] }\n')
    (consumer / "bridge.blood").write_text(program.replace("DNS_PORT", str(dns.getsockname()[1]))
                                          .replace("HTTP_PORT", str(http.getsockname()[1])))
    subprocess.run([os.environ.get("BLOOD", "blood"), "test", "example_bridge", "--engine", "native",
                    "--release", "--guard=underflow"], cwd=directory, check=True, timeout=120)
    assert done.wait(5)
    print("PASS external consumer using runtime epoll and DNS lookup followed by loopback HTTP")
