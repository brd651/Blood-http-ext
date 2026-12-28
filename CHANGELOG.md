# Blood-http

## 2.0.0

Breaking: use `blood_http_ext` from `packages/http_ext` and the renamed optional adapters. The project directory is `blood-http-ext`.

Replace `ConnectionPool` with `OriginPool`. Supply the authority, idle timeout, addresses, expiry and DNS generation. Keep a `RequestProgress` per exchange. Use `encode_chunk` for a buffered chunk and `std.sys.Random` for client masks. The two chunk decoding paths now share one parser.

See [feature contracts and migration](docs/features.md) for the new boundaries.

## 1.3.0

Validate request authority and target forms. Centralize body and tunnel
rules, interim responses and expectations. Bound WebSocket upgrades,
origin pools, grouped capacity and cancellable waiters. Add redirect
decisions, trailer access and optional verified TLS connection reuse.

Handle `Busy` and `Cancelled` in exhaustive error matches. `Checkout.detach`
now needs `Linux` and `std.Unsafe` to return its permit. Allow one eventfd
per cleartext pool and a duplicate per active checkout. Rebuild credentials
after cross-origin redirects. Rotate the relevant binding generation
whenever the trust set, client credentials, DNS or address list changes.

## 1.2.0

Adds streaming server state, nonblocking readiness, origin-specific pools, resolved targets, and an optional native TLS transport. See [integration](integration/README.md) for the existing TLS provider and the combined consumer.

The source kit includes the 1.0 API baseline and the current core and adapter snapshot. Rebuild consumers with the selected compiler. Existing source entry points remain available.
