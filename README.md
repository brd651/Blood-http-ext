# Blood HTTP 1.3.0

Validate request authority and target forms. Centralize body and tunnel
rules, interim responses and expectations. Bound WebSocket upgrades,
origin pools, grouped capacity and cancellable waiters. Add redirect
decisions, trailer access and optional verified TLS connection reuse.

Handle `Busy` and `Cancelled` in exhaustive error matches. `Checkout.detach`
now needs `Linux` and `std.Unsafe` to return its permit. Allow one eventfd
per cleartext pool and a duplicate per active checkout. Rebuild credentials
after cross-origin redirects. Rotate the relevant binding generation
whenever the trust set, client credentials, DNS or address list changes.

## HTTP/1.1 protocol and pool contracts

Request parsing validates Host and target form before dispatch. Use
`request_authority` for routing authority and `request_path` for the path
and query. Absolute-form uses the URI authority. CONNECT requires an explicit
port and OPTIONS permits the asterisk form. Bracketed IPv6 literals are checked.
The formatter uses the same validation.

`response_body` distinguishes informational replies, upgrade, tunnel, empty
and payload responses. A 205 response carries zero content and a persistent
response is explicitly delimited. HEAD suppresses content. A successful
CONNECT or 101 requires an explicit handoff of the transport and buffered
bytes. The simple server refuses a successful CONNECT.

`ServerStream.inform` preserves request state. Check `expectation` after
headers and before waiting for a body. Send 100 when appropriate or call
`refuse` with a final status and close. Only a final response completes the
ordinary session. `handoff` ends HTTP ownership after the caller validates
the upgrade or tunnel. Track upgraded owners with `UpgradeRegistry`, send
close frames during drain and close transports by their recorded deadline.
`websocket_client_frame` obtains a fresh mask from the OS.

`OriginPool.limits` bounds active and total connections. Use
`OriginPool.release` with `reusable=false` on failed checkouts so the active
count is returned. `OriginPool.discard` and `OriginPool.detach` reconcile
immediately. Legacy `close_checkout` and `Checkout.detach` return permits
through an eventfd, reconciled on the next pool operation. Each pool may hold
one notification descriptor and each checkout one duplicate while active.
`PoolWaitQueue` offers bounded FIFO admission
with cancellation and absolute deadlines. Poll it on resource release or
deadline wakeup. `PoolGroup` and `GroupedPool` reserve aggregate capacity
across cleartext origins. Close grouped pools through their issuing group.
Group capacity counts connection slots. Include notification descriptors in
the process descriptor budget. Limits cannot be raised above a group ceiling
or reduced below the currently held slots.
Connect attempts share the original deadline and allow a stalled address to
fall back when alternatives remain.

`BodyReader.trailers` returns validated trailer fields after completion.
`RedirectPolicy` supplies bounded, opt-in decisions for safe requests and
303 transitions. Cross-origin decisions require explicit permission and
instruct the caller to remove credentials and cookies. Rebuild headers for
the new authority. No redirects or cookie storage occur automatically.

The optional TLS adapter provides `SecurePool` and `SecureGroup`.
Bind the original authority, port, DNS generation, expiry, trust and identity
generations and an address generation. On a fresh ticket establish a verified
stream using the matching provider configuration. Release the ticket with
the stream after a complete exchange or abandon it after a failed handshake
or a consumed stream. Drain before closing and return all tickets. Rotating a
binding retires idle streams and prevents old active streams returning to the
pool. Use `bind_zero` only for a DNS result with TTL zero, then acquire with
`once=true` for its single uncached exchange. No plaintext fallback is used.
Authorize protected requests against current policy on every request.

[Release changes](CHANGELOG.md) · [Verification and rollback](docs/release.md) · [Reporting issues](SECURITY.md)

## Streaming and connection lifecycle

The additive `ServerStream` in `packages/http/server_stream.blood` tracks
incremental request parsing, bounded body delivery, response payload progress,
idle and total deadlines, and timed drain. The driver retains unconsumed input
and acknowledges only bytes actually sent. Check the deadline before each
step and call `progress` only after real I/O. Once draining, finish the
current request and close without accepting another. Abort on failed I/O.
Use `try_read`, `try_write` and `try_accept` for nonblocking operations.
An empty option means readiness must be awaited.

The optional `adapters/runtime` package attaches a socket to the runtime
poller and reserves declared bytes and a descriptor from the runtime budget.
Detach before closing the socket. The session driver owns buffers and socket
lifetimes and adjusts read/write interest when downstream capacity changes.
The caller must retain pipelined bytes and bound dispatch work per session.

`OriginPool` owns idle sockets for one authority. Use the DNS adapter's
`resolve_targets` and `refresh` to update candidates and monotonic expiry.
Resolve again on configuration changes or expiry. Keep the original authority
for Host and TLS verification. A checkout owns its socket until released or
closed. Use `Checkout.send` and `Checkout.receive` to borrow the owned socket
for I/O. Use `Checkout.detach` to transfer ownership out of the pool.
Return only fully consumed reusable responses. Discard on failure.
`send_request` updates `RequestProgress` after each successful write.
Any failure after a prefix was sent has uncertain delivery. Never automatically
replay an unsafe request. Keep TLS identity and trust configurations in
separate pools when using the optional existing Blood-TLS adapter.

A bounded HTTP/1.1 and WebSocket library for Blood 0.0.25 on Linux x86-64.
The codec uses caller-owned buffers. The optional TCP transport uses Linux
syscalls and native send/receive interfaces, with no external libraries.

## HTTP

Import `blood_http`. `request_head` and `response_head` encode headers into
a mutable byte buffer and return the number of bytes written. Send the body
separately. `parse_head` returns spans into the original input and framing
information. `view` and `header` retrieve those spans. Requests require one
Host header. Duplicate Content-Length, conflicting Transfer-Encoding and
Content-Length, unsupported transfer codings and folded headers are rejected.

`parse_message` decodes a complete fixed-length, chunked or close-delimited
message into a separate output buffer. It returns the head, decoded body
length and consumed input length. Incomplete input returns Incomplete.
For a HEAD response set no_body. Its advertised Content-Length may exceed
the decoded-body limit. Close-delimited responses require eof.
Chunk extensions are skipped and trailers are validated and discarded.
Limits are 32 KiB for headers, 100 header fields and 1 MiB for decoded bodies.
Buffer exhaustion is reported explicitly.

For network operations provide `blood_http.Linux` and `std.Unsafe`.
`listen`, `connect` and `accept` return owned sockets. Close each with
`close(move socket)`. Address integers use network octet order, with ports
in host order. Deadlines are absolute `std.perf.now_ns()` timestamps.
`read_message` accepts already buffered bytes and returns the consumed and
total buffered counts. Preserve any bytes after the consumed boundary for
the next message, including bytes after an upgrade. `exchange` sends a
pre-encoded request and reads a response. `respond` sends a fixed-length
response. Discard the socket after a write error because a prefix may have
been sent. For persistent connections, use the pool below. The optional
[DNS adapter](adapters/dns/) resolves a host via Blood-dns.

## WebSocket

Generate 16 random bytes with `random`, encode them with `websocket_key`,
and use `websocket_request_head` for a client handshake. Validate the reply
with `websocket_response`. A server validates a parsed request with
`websocket_request`, then sends `websocket_response_head` with the returned
accept value. No extensions or subprotocol negotiation is implemented. Client validation
rejects responses that select either one.

`parse_frame` checks masking direction, reserved bits, size encoding and
control frames, then writes the unmasked payload into caller storage.
`encode_frame` accepts an optional mask. Clients must generate a fresh random
four-byte mask for every frame. `WsState.consume` checks fragmentation and
UTF-8 across frames, including interleaved control frames. Discard state
after an error. Applications handle ping/pong and closing responses.

The native tests cover framing ambiguity, chunks, the RFC handshake vector,
masked frames, fragmented UTF-8 and a local TCP exchange. The default demo
performs a silent in-memory self-check.

## Build on Linux x86-64

Use Blood 0.0.25 with its bundled standard library, Clang 21, GNU Make
and coreutils. Set `BLOOD` and `BLOOD_CC` if they are outside PATH.
`make verify` checks the workspace, runs the native tests at one thread,
repeats them optimized at four threads with underflow guards and runs
the release example. The example exits silently on success.

```sh
make verify
.work/http_demo
```

For a separate static build, set `RUNTIME` to a local blood-runtime 1.15.0
checkout and run `make static` with GNU binutils installed. The default
path is `../blood-runtime`. The target links the example with the native
Blood Linux host and checks the executable for dynamic dependencies.

## 1.0 API

`BodyReader.new` accepts the framing from `parse_head` and a total
payload limit. Call `feed` with the available wire bytes and a reusable
output slice. It returns consumed and produced counts. Retain unconsumed
input, deliver produced bytes before reading more, and call until `done`.
This interface can be fed from a cleartext socket or an existing Blood-TLS
transport. The incremental chunk decoder accepts bounded chunk extensions and validates trailers.
A failed reader must be discarded.

`ConnectionPool` keeps bounded idle connections for one explicit address.
Return a socket only after consuming the entire response and checking
`persistence`. Close failed or stale sockets. The caller owns checked-out
sockets. `ServerGate` bounds admission and tracks outstanding work through
shutdown. Call `finish` after each accepted connection has been closed.
`WsSession` tracks fragmentation, UTF-8, message limits and close state
in both directions. The caller handles ping/pong and supplies fresh random
client masks.

The transport interface is byte-oriented. Use the existing Blood-TLS
project for encrypted connections. No TLS implementation is included here.

`HeadReader.feed` collects only through the header terminator into a
persistent caller buffer. Finish with `finish` to validate the header and
obtain the framing. Keep the same buffer across feeds. BodyReader handles
the remaining bytes with bounded output and an explicit total limit.
The native suite includes a 64 MiB body through reusable 64 KiB buffers.

`ConnectionPool.exchange` sends a complete encoded request and receives a
bounded response, skipping informational responses. For streaming, use
`read_response_head` and `BodyReader` with caller-owned buffers. A successful
upgrade or CONNECT transfers the socket and any buffered bytes to the caller.
`serve_connection` serves bounded persistent requests with an idle deadline.
`serve_one` owns the accepted socket and updates the admission gate. Shutdown
stops new admissions and drains active connections through `finish`.

For externally owned Blood-TLS connections, use `WriteCursor` to acknowledge
partial writes and `HeadReader` / `BodyReader` to process decrypted input.
The caller retains the TLS connection and drives its readiness. The native
suite exercises this byte transport with simulated short writes and a response.

`stream_body` drives a cleartext socket into a bounded consumer callback
with caller-provided wire and output buffers. It preserves pipelined bytes
at the start of the wire buffer and returns their count. Copy or consume
header fields before calling because the wire buffer is reused. A consumer
that returns false aborts the operation and the connection must be closed.
For TLS, drive the same BodyReader with decrypted bytes from the existing
connection and apply backpressure when the consumer is full.

The high-level pool binds to the first request's Host header, rejects a
different host, validates the HEAD flag and honors Connection: close.
Its default idle timeout is 30 seconds. Set `idle_timeout` in nanoseconds
to change it, or zero to disable caching. Expired sockets close on checkout.
Low-level take/put callers remain responsible for origin and response
ownership. The pool does not automatically retry a failed request.

The server suppresses bodies for HEAD, 204 and 304 responses. WebSocket
sessions expose `pong` for echoing a ping payload and `close_reply` for
the close handshake. After receiving close, sending application data fails.

For large fixed-length uploads and responses, encode only the head with
`stream_request_head` or `stream_response_head` and stream the content
separately. `HeadReader.finish` can accept request headers above the 1 MiB
body threshold. Set an explicit limit in `BodyReader`. The buffered helpers
retain their original limits.

The [blood_http_dns adapter](adapters/dns/) resolves an explicit address
family and port with a caller-provided resolver. Use the original host
in the request and keep a separate pool for each origin. See the
[loopback application](tests/adapters.py) for the full workspace setup.

## HTTPS and mutual authentication

The [optional TLS adapter](integration/README.md) uses the existing native
Blood-TLS workspace. Its `connect`, `accept`, `establish`, `send`, `receive` and `finish`
functions carry a common deadline. Use distinct identity, trust and DNS generations
when reusing a connection. Run `make tls` to test the six-library consumer
with the existing provider and local peers.

## Release checks

Run `make qualify` to build and check the 1.3.0 artifacts. See the
[compatibility and validation notes](docs/validation.md) for migration,
optional test dependencies and known limits. The
[API snapshot](docs/api-1.3.txt) records the package grants and declarations.
