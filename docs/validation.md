# Blood-http compatibility and validation

## 1.3.0

The native suite checks Host and target syntax, body and tunnel boundaries,
interim responses, upgrade state, trailers, redirects and saturation of a
pool on loopback. Run `make adapters` with matching DNS and runtime
sources. The [optional TLS consumer](../integration/README.md) exercises
verified requests, refusal and pool retirement against the existing native
provider. Deployment credential rollover needs separate evidence.
Run `python3 tests/ht07_peer.py` for the optional Go 1.27.5 peer.

See the [1.3 API snapshot](api-1.3.txt), [migration notes](../CHANGELOG.md)
and [release checks](release.md).

## 1.2.0

The runtime monitor checks fast and stalled clients, freezes response
content across partial writes and drains admitted sessions. A controlled
resolver switches between two persistent services under one authority.
Use Blood-dns 1.2.0 for the optional DNS adapter. The separate
[combined consumer](../integration/README.md) runs HTTPS and required mTLS
with the existing TLS workspace. Run `make tls` with `BLOOD_TLS` set.
The default qualification target requires only the DNS and runtime siblings.

See [release checks](release.md) and the [1.2 API snapshot](api-1.2.txt).

## Historical 1.0.0 baseline

Keep using the original request and response helpers and
`parse_message` for buffered messages up to 1 MiB. For larger fixed-length
bodies, use `stream_request_head` or `stream_response_head`. Parse streamed
headers with `HeadReader` and enforce the payload budget with `BodyReader`.
Close a socket after a failed exchange, an ambiguous boundary or consumer
cancellation. `serve_one` serves one accepted connection synchronously.
Schedule multiple connections separately when isolation from slow clients
is required. An admission gate bounds work and tracks drain completion.

The peer test used a Python HTTP client and a local TCP server. It covered
103 responses, exact-fit chunked payloads with split terminators, connection
reuse, a 64 MiB response with 64 KiB buffers, early consumer cancellation
and a persistent Blood server. The separate adapter test built a consumer
of the HTTP, DNS and runtime packages. It used epoll, a private loopback DNS
peer and a cleartext request under one deadline. The WebSocket tests
exercise client masks, UTF-8, fragmentation, ping, pong and close.

Blood-TLS is a separate project. The transport test simulated partial writes
and decrypted input. No live HTTPS session was qualified. HTTP/2, HTTP/3
and WebSocket extension negotiation are outside this profile.

### Historical release checks

Linux x86-64, Blood 0.0.25 and its bundled standard library, Clang 21,
GNU Make, binutils, coreutils and Python 3 were used. Set `BLOOD` and
`BLOOD_CC` to absolute paths if required. For static linking and optional
runtime integration set `RUNTIME` to Blood-runtime 1.15.0. By default it
is the adjacent `../blood-runtime` directory.

* `make verify` passed all 19 core tests at one scheduler thread
  and all 19 again at four threads with release optimization and underflow
  guards. The ordinary release demo ran successfully.
* `make api` checks the [core package snapshot](api-1.0.txt) with 89
  declarations and the package capability manifest. It excludes optional adapters.
* `make static` ran the demo with the native Blood host. ELF inspection
  found no dynamic interpreter or shared-library dependencies.
* Run `make interop` and `make adapters`. Set `DNS` to the Blood-dns 1.0.0 checkout if it is outside `../blood-dns`.
* `make qualify` runs these checks and builds source and Linux x86-64
  archives with SHA-256 checksums in `.work/dist`. To verify an extracted
  archive, run `sha256sum -c SHA256SUMS` inside its root.

Python is used for test peers and release tooling only. Applications use
the Blood package directly. Use the [example manifest](../examples/http/package.blood)
as the starting point for a path dependency.
