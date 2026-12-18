[![PyPI latest](https://img.shields.io/pypi/v/olist-loafer.svg?maxAge=2592000)](https://pypi.org/project/olist-loafer/)
[![Python versions](https://img.shields.io/pypi/pyversions/olist-loafer.svg?maxAge=2592000)](https://pypi.org/project/olist-loafer/)
[![License](https://img.shields.io/pypi/l/olist-loafer.svg?maxAge=2592000)](https://pypi.org/project/olist-loafer/)
[![CI](https://github.com/olist/olist-loafer/actions/workflows/tests.yml/badge.svg)](https://github.com/olist/olist-loafer/actions/workflows/tests.yml)
[![Olist Sponsor](https://img.shields.io/badge/sponsor-olist-53b5f6.svg?style=flat-square)](http://opensource.olist.com/)


**olist-loafer** is an asynchronous message dispatcher for concurrent tasks processing, with the following features:

* Encourages decoupling from message providers and consumers
* Easy to extend and customize
* Easy error handling, including integration with sentry
* OpenTelemetry tracing of every message, continuing the trace of its publisher
* Easy to create one or multiple services
* Generic Handlers
* Amazon SQS integration

---
:information_source: Currently, only AWS SQS is supported

---

## How to use

A simple message forwarder, from ``source-queue`` to ``destination-queue``, sharing
one SQS client:

```python
import asyncio

from aiobotocore.session import get_session
from loafer.dispatchers import LoaferDispatcher
from loafer.ext.aws.handlers import SQSHandler
from loafer.ext.aws.routes import SQSRoute


async def main() -> None:
    async with get_session().create_client("sqs") as sqs_client:
        routes = [
            SQSRoute(
                "source-queue",
                {"client": sqs_client, "options": {"WaitTimeSeconds": 20}},
                handler=SQSHandler("destination-queue", client=sqs_client),
            ),
        ]
        dispatcher = LoaferDispatcher(routes)
        try:
            await dispatcher.dispatch_providers()
        finally:
            dispatcher.stop()


if __name__ == "__main__":
    asyncio.run(main())
```

See [Running](docs/source/managers.rst) for how to stop on `SIGTERM` and tune the
dispatcher.

## Agent Skills

Following the [Library Skills](https://library-skills.io/) project, the installed
package includes Agent Skills under `loafer/.agents/skills/` to help coding agents
work with the library: `olist-loafer`, to integrate and use it, and
`olist-loafer-upgrade`, to upgrade a project to a newer release.

## How to contribute

See [CONTRIBUTING.md](CONTRIBUTING.md). Notable changes are listed in
[CHANGELOG.md](CHANGELOG.md).
