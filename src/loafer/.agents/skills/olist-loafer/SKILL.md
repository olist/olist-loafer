---
name: olist-loafer
description: Official olist-loafer usage guidance. Use when writing, configuring or troubleshooting a loafer service, including SQSRoute and SNSQueueRoute, handlers and error handlers, message translators, custom providers, running LoaferDispatcher with a shared SQS client, the SQS and SNS handlers, the Sentry error handler, and OpenTelemetry tracing.
---

# olist-loafer

Official olist-loafer skill for using the library's current APIs and conventions.
The distribution is `olist-loafer`; the package is imported as `loafer`.

Use this skill when changing an application where `olist-loafer` is already
installed. It describes consumer-side integration and usage; do not modify the
olist-loafer library itself unless the user asks to change the library.

## Quick Reference

- Consume an SQS queue: `loafer.ext.aws.routes.SQSRoute`; for an SQS queue
  subscribed to an SNS topic, `loafer.ext.aws.routes.SNSQueueRoute`. See
  [Routes](#routes).
- Run the service: `await loafer.dispatchers.LoaferDispatcher(routes).dispatch_providers()`
  under `asyncio.run`, with one aiobotocore SQS client shared by every route,
  its `max_pool_connections` sized for the routes plus the workers. See
  [Running](#running).
- A handler receives `(message, metadata)` and returns `True` to delete the
  message from the queue, or `False` to leave it there. See
  [Handlers](#handlers).
- Delete a message from anywhere in the handler: raise
  `loafer.exceptions.DeleteMessage`.
- Report failures to Sentry: `loafer.ext.sentry.sentry_handler()`, with the
  `olist-loafer[sentry]` extra. See [Error handlers](#error-handlers).
- Trace every message with OpenTelemetry: install the
  `olist-loafer[opentelemetry]` extra and configure the OpenTelemetry SDK.
  See [Tracing](#tracing).
- Forward messages to another queue or topic:
  `loafer.ext.aws.handlers.SQSHandler` and `SNSHandler`.
- Type-check the aiobotocore clients loafer accepts: install
  `types-aiobotocore[sns,sqs]` in the project's type-checking dependencies;
  olist-loafer does not install the stubs.

## Routes

A route ties a provider (where messages come from), an optional message
translator, a handler and an optional error handler.

```python
from loafer.ext.aws.routes import SNSQueueRoute, SQSRoute

routes = [
    SQSRoute("orders-queue", handler=handle_order),
    SNSQueueRoute(
        "https://sqs.sa-east-1.amazonaws.com/123456789012/events-queue",
        {"options": {"WaitTimeSeconds": 20, "MaxNumberOfMessages": 10}},
        handler=handle_event,
        name="events",
        error_handler=report_error,
    ),
]
```

- The first argument is a queue name or a queue URL. Names are resolved once
  with `GetQueueUrl` and cached.
- The second argument, `provider_options`, takes `options` (passed to SQS
  `ReceiveMessage`, such as `WaitTimeSeconds`, `MaxNumberOfMessages` and
  `VisibilityTimeout`) and either aiobotocore client options
  (`region_name`, `endpoint_url`, `aws_access_key_id`, ...) or a ready
  `client`. Without them, aiobotocore reads the usual AWS environment
  variables and configuration files. Set `WaitTimeSeconds` to use long
  polling instead of polling an empty queue in a tight loop.
- `handler`, `name`, `message_translator` and `error_handler` are keyword-only.
  `name` defaults to the queue.
- `SQSRoute` decodes the message `Body` as JSON (`SQSMessageTranslator`);
  `SNSQueueRoute` unwraps the SNS envelope and decodes its `Message` as JSON
  (`SNSMessageTranslator`). Pass `message_translator=None` to receive the raw
  SQS message, or another `AbstractMessageTranslator`.
- When a translator cannot decode a message, or the decoded content is falsy
  (such as `{}`, `[]` or `null`), the route raises `ValueError`, which goes to
  the error handler.

Pass every route the same aiobotocore client, as in [Running](#running):
without one, the route creates and closes a client for every request it makes.
A client given to loafer is used as is and never closed; manage its lifetime
yourself:

```python
SQSRoute("orders-queue", {"client": sqs_client}, handler=handle_order)
```

## Handlers

A handler is a function, a coroutine function, or an object with a `handle`
method, sync or async. It receives the translated content and the metadata
(for SQS, the message attributes, receipt handle and so on, without the
`Body`).

```python
from loafer.exceptions import DeleteMessage


async def handle_order(message, metadata):
    if message.get("test"):
        raise DeleteMessage  # acknowledge without processing
    await process(message)
    return True  # delete the message from the queue
```

- Return `True` to acknowledge the message (delete it from SQS). Return
  `False`, or anything falsy, to leave it in the queue: it comes back after
  its visibility timeout.
- Synchronous handlers run in a thread, with the caller's context variables;
  prefer async handlers for I/O.
- An object handler may define `stop()`; it is called when the service stops.
- `SQSHandler("queue-name-or-url", client=sqs_client)` and
  `SNSHandler("topic-arn", client=sns_client)` publish the message,
  JSON-encoded, and return `True`. Subclass them and call
  `await self.publish(message, encoder=None)` to publish something else. Pass
  the full topic ARN to `SNSHandler`.

## Error handlers

Unhandled exceptions from the handler (or translator) are logged and passed to
the route's `error_handler(exc_info, message)`, sync or async. It returns
`True` to delete the message, `False` to keep it. Without an error handler,
the message is kept.

```python
import sentry_sdk
from loafer.ext.sentry import sentry_handler

sentry_sdk.init(...)
report_error = sentry_handler(delete_message=False)
```

`sentry_handler` sends the exception to Sentry, with the message as extra
data, and returns `delete_message`, which is keyword-only.

## Tracing

With the `olist-loafer[opentelemetry]` extra installed, loafer traces messages
through the OpenTelemetry API, with no code to change. Configure the
OpenTelemetry SDK (tracer provider, exporter, propagators) in the application
as usual; without an SDK, no span is recorded. Tracing is enabled whenever
`opentelemetry-api` 1.46+ and `opentelemetry-semantic-conventions` 0.67b0+
can be imported, even when another package installed them, and stays
disabled with older releases.

- Every message is processed in a `process <queue>` span of kind `CONSUMER`,
  covering the handler, the error handler and the deletion of the message.
  It is the current span while the handler runs, sync or async.
- The span has `messaging.system.name` (`aws.sqs`), `messaging.destination.name`,
  `messaging.operation.name` and `messaging.operation.type` (`process`),
  `messaging.message.id` and `aws.sqs.queue.url`, following the semantic
  conventions for messaging, which are not stable yet.
- An exception from the handler, or its cancellation (as by `worker_timeout`),
  sets `error.type` and the `ERROR` status. `DeleteMessage` and returning
  `False` do not.
- When the message carries a trace context, the span is a child of (and
  linked to) the span that published it, so one trace follows the message.
  The context is read from the SQS message attributes, or from the SNS
  envelope for an SNS subscription without raw message delivery.
- To receive that context, `SQSProvider` adds the propagation fields
  (`traceparent`, `tracestate` and `baggage` by default) to the
  `MessageAttributeNames` of `ReceiveMessage`, so they also show up in the
  handler's metadata.
- The publisher must send the context in the message attributes.
  `SQSHandler` and `SNSHandler` do, publishing in a `send <queue>` or
  `publish <topic>` span of kind `PRODUCER`. The OpenTelemetry
  instrumentation of botocore (which also covers aiobotocore) only does it
  for SNS `Publish`, and the instrumentation of `boto3sqs` for SQS sends made
  with boto3. Any other publisher, such as code calling `send_message` with
  aiobotocore directly, must inject it itself, with
  `opentelemetry.propagate.inject` into a dict sent as `String` message
  attributes.
- SQS and SNS count the message attributes in the size of the message: a
  message close to the maximum size, or published with a large baggage, may
  no longer fit once the trace context is sent with it.
- A custom provider overrides `trace_attributes(message)`, returning the span
  attributes (at least `messaging.system.name` and `messaging.destination.name`),
  and `trace_carrier(message)`, returning the message headers that carry the
  trace context. Both default to empty: the span is then named after the
  route and starts a new trace.

## Running

Open one aiobotocore SQS client, build the routes with it, and run a
`LoaferDispatcher` with `asyncio.run`:

```python
import asyncio
import contextlib
import signal

from aiobotocore.config import AioConfig
from aiobotocore.session import get_session
from loafer.dispatchers import LoaferDispatcher
from loafer.ext.aws.routes import SQSRoute


async def main() -> None:
    # Stop on SIGTERM, as on SIGINT (Ctrl+C)
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    assert task is not None
    signal.signal(signal.SIGTERM, lambda *_: loop.call_soon_threadsafe(task.cancel))

    workers = 10
    # One connection per route (2 here) and one per worker
    config = AioConfig(max_pool_connections=2 + workers)
    async with get_session().create_client("sqs", config=config) as sqs_client:
        routes = [
            SQSRoute(
                "orders-queue",
                {"client": sqs_client, "options": {"WaitTimeSeconds": 20}},
                handler=handle_order,
            ),
            SQSRoute(
                "refunds-queue",
                {"client": sqs_client, "options": {"WaitTimeSeconds": 20}},
                handler=handle_refund,
            ),
        ]
        dispatcher = LoaferDispatcher(routes, workers=workers, queue_size=100)
        try:
            await dispatcher.dispatch_providers()
        finally:
            dispatcher.stop()


if __name__ == "__main__":
    # A stop by a signal is not an error
    with contextlib.suppress(asyncio.CancelledError, KeyboardInterrupt):
        asyncio.run(main())
```

- Size the shared client's pool with `AioConfig(max_pool_connections=...)`:
  at least the number of routes plus `workers`. Each route holds a
  connection during its `ReceiveMessage` long poll (up to 20 seconds) and
  each worker needs one to delete its message; with the default pool of 10,
  deletes and fetches stall behind the long polls once they need more. A
  handler using the same client runs in its worker before the delete and
  needs no extra connection, unless it makes concurrent requests.
- Build the routes inside the `async with` block, in a function that takes
  the client (and any other shared client, such as an HTTP client for the
  handlers), so that they never outlive it.
- `dispatch_providers()` runs until it is cancelled. Cancelling it cancels the
  messages being processed and leaves them in the queue. `dispatcher.stop()`
  calls `stop()` on the providers and class-based handlers.
- `asyncio.run` cancels the main task on `SIGINT`; the signal handler above
  does the same on `SIGTERM`, which container platforms send to stop a
  service. Suppressing `CancelledError` and `KeyboardInterrupt` around
  `asyncio.run` makes such a stop exit with status 0, without a traceback.
  The handler cancels the task through `loop.call_soon_threadsafe`, as
  `asyncio.run` does for `SIGINT`, so that the event loop wakes up.
- `workers` (default: the number of routes, at least 5) is how many messages
  are processed concurrently; `queue_size` (default: 10 per route) bounds the
  messages fetched but not yet processed.
- `worker_timeout=30` cancels a message's processing after that many seconds
  and leaves it in the queue.
- `await dispatcher.dispatch_providers(forever=False)` fetches one batch from
  each route, processes it, and returns, for scripts.
- Logs go to the `loafer` logger, which has a `NullHandler`; configure
  logging in the application to see them.

## Custom providers

Subclass `loafer.providers.AbstractProvider` and pass it to
`loafer.routes.Route`:

```python
from loafer.providers import AbstractProvider
from loafer.routes import Route


class MyProvider(AbstractProvider):
    async def fetch_messages(self):
        return [...]  # an empty list when there is nothing to process

    async def confirm_message(self, message):
        # Acknowledge: the message must not be delivered again.
        pass

    async def message_not_processed(self, message):
        # Optional.
        pass

    def stop(self):
        # Optional clean-up.
        pass


route = Route(MyProvider(), handler=handle_order, name="mine")
```

`fetch_messages` is called in a loop for as long as the service runs, so it
must wait (for example, long polling) instead of returning immediately when
there is nothing to fetch.

## Testing

- Call the handler directly with a message and metadata, without loafer.
- To test a route end to end, use a provider that returns a fixed list, or
  an SQS client pointed at a local endpoint (`endpoint_url`), and
  `await LoaferDispatcher(routes).dispatch_providers(forever=False)` in an
  async test.
