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
