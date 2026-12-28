# Blood HTTP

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
been sent. The library does not provide TLS, DNS lookup or connection pooling.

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
