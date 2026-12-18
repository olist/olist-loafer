---
name: olist-loafer-upgrade
description: Upgrade guidance for olist-loafer. Use when upgrading a project to a newer olist-loafer release, or when fixing code broken or warned about by such an upgrade, such as calls to the Sentry error handler sentry_handler.
---

# olist-loafer upgrade

Find the sections for every release between the installed version and the
target version, and apply them in order. For how to use the current APIs, see
the `olist-loafer` skill.

## Unreleased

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
