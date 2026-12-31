# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

This project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- `SNSHandler` accepts topic ARNs of other partitions, such as `arn:aws-cn:sns:...`, instead of treating them as topic names.

## [8.1.0] - 2026-12-30

### Added

- OpenTelemetry tracing, enabled when the packages of the `opentelemetry` extra are installed: the dispatcher processes every message in a `process` span, a child of the span that published it, and `SQSHandler` and `SNSHandler` publish in a span and send its trace context in the message attributes. Span names and attributes follow the semantic conventions for messaging.
- `AbstractProvider.trace_attributes` and `AbstractProvider.trace_carrier`, for custom providers to describe their messages to the `process` span.

### Changed

- When the packages of the `opentelemetry` extra are installed, with or without the extra, `SQSProvider` adds the message attributes that carry the trace context (`traceparent`, `tracestate` and `baggage` by default) to `MessageAttributeNames`.

### Fixed

- `SQSMessageTranslator` no longer removes `Body` from the original message, so error handlers receive the complete message.

## [8.0.0] - 2026-12-18

### Added

- `olist-loafer` and `olist-loafer-upgrade` Agent Skills, following the [Library Skills](https://library-skills.io/) project, bundled with the package for integrating and using the library and for upgrading to a newer release.
- Support for Python 3.15.

### Changed

- **Breaking:** Require aiobotocore 3.
- **Breaking:** `SQSRoute` and `SNSQueueRoute` mark an omitted `message_translator` with a sentinel instead of `...`, so passing `message_translator=...` no longer selects the default translator.
- Require `typing-extensions` 4.16 or newer on Python 3.14 and older, for `sentinel`.
- Depend on `asyncio-extensions` to run synchronous handlers and to stop the dispatcher workers.
- **Breaking:** No longer depend on `types-aiobotocore`, which is only needed for type checking.
- Import `aiobotocore.session` lazily on Python 3.15, until the first client is created without `client=`.

### Deprecated

- `LoaferManager` and `LoaferRunner`: run `LoaferDispatcher.dispatch_providers()` with `asyncio.run`, sharing one SQS client between the routes.

### Removed

- **Breaking:** Passing `delete_message` to `sentry_handler` positionally, or passing it a custom `sentry_sdk` or `Hub`, deprecated in 7.0.0.
- `loafer.exceptions.TerminateTaskGroup`, added in 7.1.0b1 for internal use.

### Fixed

- `loafer.ext.sentry` works with sentry-sdk 3, which removed `sentry_sdk.Hub`.
- Require `typing-extensions` on Python 3.12, where `loafer` imports `deprecated` from it.

## [7.1.0b1] - 2025-11-28

### Added

- A `worker_timeout` argument to `LoaferDispatcher` that cancels the processing of a message after that many seconds.
- Support for Python 3.14.

### Changed

- The dispatcher stops its task group as recommended by `asyncio`.

## [7.0.0] - 2025-04-02

### Added

- Type annotations, with a `py.typed` marker.

### Changed

- **Breaking:** `DeleteMessage` is a `BaseException`.
- `sentry_handler` takes `delete_message` as a keyword argument.

### Deprecated

- Passing `delete_message` to `sentry_handler` positionally, or passing it a custom `sentry_sdk` or `Hub`.

### Removed

- **Breaking:** Support for Python 3.9 and 3.10.
- **Breaking:** The SQS backoff factor.

### Fixed

- Synchronous handlers run with the caller's context variables.

For earlier versions, see the [GitHub releases](https://github.com/olist/olist-loafer/releases).

[unreleased]: https://github.com/olist/olist-loafer/compare/8.1.0...HEAD
[8.1.0]: https://github.com/olist/olist-loafer/compare/8.0.0...8.1.0
[8.0.0]: https://github.com/olist/olist-loafer/compare/7.1.0b1...8.0.0
[7.1.0b1]: https://github.com/olist/olist-loafer/compare/7.0.0...7.1.0b1
[7.0.0]: https://github.com/olist/olist-loafer/compare/6.3.0...7.0.0
