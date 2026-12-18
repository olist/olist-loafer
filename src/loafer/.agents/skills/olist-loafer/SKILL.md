---
name: olist-loafer
description: Official olist-loafer usage guidance. Use when writing, configuring or troubleshooting a loafer service, including SQSRoute and SNSQueueRoute, handlers and error handlers, message translators, custom providers, LoaferManager and LoaferDispatcher, the SQS and SNS handlers, and the Sentry error handler.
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
- Run the service: `loafer.managers.LoaferManager(routes).run()`. See
  [Running](#running).
- A handler receives `(message, metadata)` and returns `True` to delete the
  message from the queue, or `False` to leave it there. See
  [Handlers](#handlers).
- Delete a message from anywhere in the handler: raise
  `loafer.exceptions.DeleteMessage`.
- Report failures to Sentry: `loafer.ext.sentry.sentry_handler()`, with the
  `olist-loafer[sentry]` extra. See [Error handlers](#error-handlers).
- Forward messages to another queue or topic:
  `loafer.ext.aws.handlers.SQSHandler` and `SNSHandler`.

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

A pre-built aiobotocore client is used as is, and loafer never closes it;
manage its lifetime yourself:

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
- `SQSHandler("queue-name-or-url")` and `SNSHandler("topic-arn")` publish the
  message, JSON-encoded, and return `True`. Subclass them and call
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
data, and returns `delete_message`. Pass `delete_message` by keyword only, and
do not pass `sentry_sdk` or a `Hub`: both are deprecated.

## Running

```python
from loafer.managers import LoaferManager

if __name__ == "__main__":
    LoaferManager(routes, workers=10, queue_size=100).run()
```

- `run()` blocks, running its own event loop until `SIGINT` or `SIGTERM`; do
  not call it from inside a running event loop. It needs a platform with
  `loop.add_signal_handler` (Linux or macOS, not Windows).
- `run(forever=False)` fetches one batch from each route, processes it, and
  stops, for scripts. It closes the event loop, so it runs only once per
  process. `run(debug=True)` enables asyncio debug mode.
- `workers` (default: the number of routes, at least 5) is how many messages
  are processed concurrently; `queue_size` (default: 10 per route) bounds the
  messages fetched but not yet processed.
- To cancel slow messages, build the dispatcher yourself:
  `LoaferDispatcher(routes, worker_timeout=30)` cancels a message's processing
  after that many seconds and leaves it in the queue; `LoaferManager` does not
  take this argument. From async code, run
  `await dispatcher.dispatch_providers()` and call `dispatcher.stop()` on
  shutdown.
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
  async test. Do not use `LoaferManager.run` in tests: it closes the event
  loop, so a second call in the same process fails.
