# Recover a release after loss of acknowledgment

Run `python -B examples/review_outbox.py` from this repository. It takes the
revision-2 publication from the existing WAL Agent and stages it in a sender
SQLite file. A separate SQLite file represents the receiver. A child process
exits after the receiver commits but before the dispatcher sees its receipt.
A new process opens the same files and tries the immutable stream/revision key.

| After two dispatch attempts | Receiver effects | Sender receipt |
| --- | ---: | ---: |
| Same key, durable receiver deduplication | 1 | 1 (original) |
| Same key, no recipient deduplication | 2 | 2 (new) |

The intent and outbox row commit together; recipient effect and inbox receipt
also commit together, in a different database. Reusing a key with different
content is rejected. An attempted dispatch is not proof it reached the receiver.
A previous successful acknowledgment avoids a further send. No external service
is called. This is a single-dispatcher, append-only simulation; it does not
test competing senders, retention, ordering, delivery over real networks, or
exactly-once transport. Without the receiver contract, a missing reply means
unknown outcome, not necessarily safe to retry.

References: [Debezium's Outbox Event Router](https://github.com/debezium/debezium/blob/main/documentation/modules/ROOT/pages/transformations/outbox-event-router.adoc)
([Apache-2.0](https://github.com/debezium/debezium/blob/main/LICENSE.txt))
and [Stripe's recipient idempotency contract](https://docs.stripe.com/api/idempotent_requests).
The examples here are original; no upstream code, Kafka services, or Stripe calls.

## When the receiver cannot deduplicate or tell us the outcome

`python -B examples/review_unknown_delivery.py` starts two fresh interruption
scenarios. The sender reserves one attempt durably before invoking transport.
In one case it exits just before calling the receiver; in the other it exits
just after the receiver commits. In both, sender state (key, body, reservation,
missing receipt and contract) is identical. The test observer sees 0 vs. 1
receiver writes, but recovery receives no receiver path or status interface.
Both cases persist `unknown` and make zero additional transport calls across
two independent restarts. This avoids a duplicate, not a missed delivery.

The retry-safe flag is a caller assertion about the receiver, not a probe. It
must be established before the first attempt and still hold during recovery.
An opaque or legacy reservation cannot be retroactively upgraded. The
`no-dedup` control in the earlier demo deliberately lies about this contract to
show the effect of blind retry; it is not a production mode. Existing databases
need the sender schema initialized before using the updated dispatch API.
There is no automatic resolution of unknown outcomes or real network/ordering
test.

Design references: [RFC 9110 §9.2.2](https://www.rfc-editor.org/rfc/rfc9110.html#section-9.2.2)
and [urllib3 Retry](https://urllib3.readthedocs.io/en/stable/reference/urllib3.util.html#urllib3.util.Retry)
([MIT](https://github.com/urllib3/urllib3/blob/main/LICENSE.txt)). Its distinction
between errors before sending and read errors after sending informs the design;
transport exceptions alone are not proof of non-application in this demo.
No upstream code is copied.
