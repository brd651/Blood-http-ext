# Native six-package consumer

The optional `blood_http_ext_tls` package drives an existing `tls.io` handshake and stream. The caller supplies the exact authority, configured trust and any client credentials. Use the external deadline mode with an absolute monotonic nanosecond deadline across DNS, connect, handshake, HTTP and shutdown. Create a fresh provider handshake and pass exclusive ownership to `establish`. Only HTTP/1.1 is accepted here. Each successful send or receive returns the next stream owner. On error the driver consumes the stream. Never close a borrowed descriptor or reuse an uncertain exchange.

Pass an empty buffer to `receive` and keep unconsumed bytes across HTTP reader calls. One record can contain several messages or part of a message. Maintain a fresh `Progress` record per send. It tracks attempted and accepted plaintext independently of delivery. Recheck `Binding.matches` when retiring idle streams and returning checked-out streams. Give every changed credential, trust set and resolver configuration a new generation. Authenticate against the actual hostname, authorize each protected request against current policy, and fail closed on verification errors.

## Integration run

Place the six sibling checkouts and Blood-runtime 1.15.0 under one parent with lowercase names such as `blood-dns-ext`. Use Blood 0.0.25 and its matching standard library. Point `BLOOD_TLS` at the existing native mTLS workspace that provides `pkg/tls`, `pkg/tls/io` and `pkg/verify`. Run `blood pkg fetch` in `blood-compression-ext` to populate the shared cache from its lock file. Then run `make tls` from `blood-http-ext`. Override `LIBRARIES` to use a different parent. The test copies the provider into a temporary consumer workspace. No TLS source is vendored here.

The test uses local test credentials only. It writes and reopens a disposable indexed recording, checks frame integrity, makes controlled DNS requests and exchanges the summary over TLS with and without required client authentication. Python owns the local DNS fixture and build orchestration. The application, certificates, TLS transport, hash and six libraries use Blood. The small recording fits inside one batch. Large application recordings should retain immutable files separately and publish a verified generation reference. These checks do not establish hardware power-loss behavior or an independent security assessment.

The checked provider is the native Milestone 3 workspace based on
`427981f4d5a53da52eaa1f70b75170bd23c2de46`. The runner matches the paths
and SHA-256 digests of its Blood sources before compilation. A different
provider needs its own verification. The exercise appends a torn frame to
the restored copy, recovers the last committed generation and serves its
summary while a one-slot storage queue is full. It cancels the two DNS
subscriptions independently, drains the queue and checks that all reserved
jobs, bytes and descriptors have returned to zero.

## Connection reuse and metadata

The native consumer checks multiple requests on a single verified stream
and independently advances the trust, client identity, address and DNS
generations while a ticket is active. An old ticket cannot repopulate the
idle list. Additional checks cover one-use TTLs, draining and capacity.
The caller also advances the trust generation when notified of a server
certificate replacement. After checking that reuse was refused, the fixture
reconnects with a new server leaf, a changed root set, a distinct client
certificate and pin, a second loopback address or a fresh DNS generation.
Each case changes one policy independently. Production reload notifications
remain the responsibility of the deploying service.

The sibling `recording` test belongs to the combined native workspace.
It writes BCS1 segments with FCS and signed interface time metadata, builds
a two-frame LZ4 recording, publishes and restores an index with a fixture MAC,
then seeks each extent and compares the decoded metadata and bytes.
