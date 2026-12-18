---
name: olist-loafer-upgrade
description: Upgrade guidance for olist-loafer. Use when upgrading a project to a newer olist-loafer release, or when fixing code broken or warned about by such an upgrade, such as calls to the Sentry error handler sentry_handler or uses of LoaferManager, or when resolving aiobotocore version conflicts or missing types_aiobotocore stubs.
---

# olist-loafer upgrade

Find the sections for every release between the installed version and the
target version, and apply them in order. For how to use the current APIs, see
the `olist-loafer` skill.

## Unreleased

### aiobotocore 3 is required

olist-loafer now depends on `aiobotocore>=3`.
Find pins of `aiobotocore`, `types-aiobotocore` and `types-aiobotocore-*`
in the project's dependency files (`pyproject.toml`, `requirements*.txt`,
lock files) and raise them to 3.0 or newer. Code that uses aiobotocore
directly, beyond passing a client to loafer, must follow aiobotocore's own
changelog for 3.0.

Before:

```toml
dependencies = ["olist-loafer", "aiobotocore>=2.5,<3"]
```

After:

```toml
dependencies = ["olist-loafer", "aiobotocore>=3"]
```

### `types-aiobotocore` is no longer installed with olist-loafer

olist-loafer no longer depends on `types-aiobotocore`; it imports the stubs
only while type checking. Projects that annotate their own code with
`types_aiobotocore_sqs` or `types_aiobotocore_sns` types, or that want type
checkers to see loafer's client annotations, must install the stubs
themselves. Find the imports with
`grep -rn "types_aiobotocore" --include=*.py .`, and add
`types-aiobotocore[sns,sqs]>=3` to the project's type-checking or development
dependencies.

Before:

```toml
[dependency-groups]
dev = ["mypy"]
```

After:

```toml
[dependency-groups]
dev = ["mypy", "types-aiobotocore[sns,sqs]>=3"]
```

### `sentry_handler` takes only `delete_message`, by keyword

`loafer.ext.sentry.sentry_handler` no longer accepts positional arguments:
passing a custom `sentry_sdk` module or `Hub`, or `delete_message`
positionally, raises `TypeError`. Both were deprecated in 7.0.0. The handler
always reports to the current Sentry scope.

Find calls to `sentry_handler` with any positional argument, for example
with `grep -rn "sentry_handler(" --include=*.py .`, and drop the first
argument; pass the second, if any, as `delete_message`.

Before:

```python
import sentry_sdk
from loafer.ext.sentry import sentry_handler

error_handler = sentry_handler(sentry_sdk, True)
default_handler = sentry_handler(sentry_sdk)
```

After:

```python
from loafer.ext.sentry import sentry_handler

error_handler = sentry_handler(delete_message=True)
default_handler = sentry_handler()
```

Keep `sentry_sdk.init(...)` where it is.

### `message_translator=...` no longer selects the default translator

`SQSRoute` and `SNSQueueRoute` used `...` as the default of
`message_translator`; they now use a private sentinel. Passing `...`
explicitly raises `TypeError: invalid message translator instance` when the
route is created. Type checkers report these calls as well: the
signature accepts only an `AbstractMessageTranslator` or `None`.

Find these calls with
`grep -rnE "message_translator\s*=\s*\.\.\." --include=*.py .`, or run mypy or
Pyrefly, which also find `...` passed through a variable, and remove the
argument to keep the default translator.

Before:

```python
SQSRoute("orders-queue", handler=handle_order, message_translator=...)
```

After:

```python
SQSRoute("orders-queue", handler=handle_order)
```

### `LoaferManager` and `LoaferRunner` are deprecated

`loafer.managers.LoaferManager` and `loafer.runners.LoaferRunner` emit a
`DeprecationWarning` and will be removed in the next major release. Run
`LoaferDispatcher.dispatch_providers()` with `asyncio.run` instead, and pass
one aiobotocore SQS client to every route: without a `client`, each route
creates and closes a new client for every `ReceiveMessage`, `DeleteMessage`
and other request it makes, while a shared client keeps one connection pool
for the whole service.

Find the affected code with
`grep -rnE "LoaferManager|LoaferRunner|loafer\.(managers|runners)" --include=*.py .`.
For each entry point:

1. Turn the routes, usually a module-level list, into a function that takes
   the SQS client, and pass `{"client": sqs_client, ...}` as the
   `provider_options` of every `SQSRoute` and `SNSQueueRoute`, merged with
   the options they already had. Routes that set their own credentials,
   region or `endpoint_url` need a client created with those options; group
   routes by configuration and open one client per group.
2. Pass `client=` to `SQSHandler` and `SNSHandler` too (an SNS client for
   `SNSHandler`).
3. Replace `LoaferManager(routes, ...).run()` with an async `main` that opens
   the client, builds the routes and awaits `dispatch_providers()`. Move
   `workers` and `queue_size` to `LoaferDispatcher`, which also takes
   `worker_timeout`.
4. Create the shared client with `AioConfig(max_pool_connections=...)` of at
   least the number of routes using it plus `workers` (per client, when the
   routes are grouped into several clients). Each route had its own clients
   before; now they share one pool, which has 10 connections by default.
   Each route holds a connection during its `ReceiveMessage` long poll (up to
   20 seconds) and each worker needs one to delete its message, so a smaller
   pool stalls deletes and fetches behind the long polls. A handler using the
   same client runs in its worker before the delete and needs no extra
   connection, unless it makes concurrent requests.
5. `LoaferManager` stopped quietly on `SIGINT` and `SIGTERM`; keep that with
   `signal.signal(signal.SIGTERM, ...)` and by suppressing
   `CancelledError` and `KeyboardInterrupt` around `asyncio.run`, as below.
6. `run(forever=False)` becomes `dispatch_providers(forever=False)`, and
   `run(debug=True)` becomes `asyncio.run(main(), debug=True)`.

Before:

```python
# routes.py
from loafer.ext.aws.routes import SNSQueueRoute, SQSRoute

routes = [
    SQSRoute("orders-queue", {"options": {"WaitTimeSeconds": 20}}, handler=handle_order),
    SNSQueueRoute("events-queue", handler=handle_event),
]

# __main__.py
from loafer.managers import LoaferManager

from .routes import routes

LoaferManager(routes, workers=10, queue_size=100).run()
```

After:

```python
# routes.py
from loafer.ext.aws.routes import SNSQueueRoute, SQSRoute


def create_routes(sqs_client):
    return [
        SQSRoute(
            "orders-queue",
            {"client": sqs_client, "options": {"WaitTimeSeconds": 20}},
            handler=handle_order,
        ),
        SNSQueueRoute("events-queue", {"client": sqs_client}, handler=handle_event),
    ]


# __main__.py
import asyncio
import contextlib
import signal

from aiobotocore.config import AioConfig
from aiobotocore.session import get_session
from loafer.dispatchers import LoaferDispatcher

from .routes import create_routes

WORKERS = 10
ROUTES = 2  # how many routes create_routes() returns


async def main() -> None:
    # Stop on SIGTERM, as LoaferManager did; asyncio.run handles SIGINT
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    assert task is not None
    signal.signal(signal.SIGTERM, lambda *_: loop.call_soon_threadsafe(task.cancel))

    # One connection per route and one per worker
    config = AioConfig(max_pool_connections=ROUTES + WORKERS)
    async with get_session().create_client("sqs", config=config) as sqs_client:
        dispatcher = LoaferDispatcher(create_routes(sqs_client), workers=WORKERS, queue_size=100)
        try:
            await dispatcher.dispatch_providers()
        finally:
            dispatcher.stop()


# LoaferManager exited with status 0 on a signal: do not report the stop as an error
with contextlib.suppress(asyncio.CancelledError, KeyboardInterrupt):
    asyncio.run(main())
```

In tests, replace `LoaferManager(routes).run(forever=False)` with
`await LoaferDispatcher(routes).dispatch_providers(forever=False)` in an async
test.
