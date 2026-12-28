# Blood-http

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
