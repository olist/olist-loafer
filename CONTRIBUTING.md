# Contributing to olist-loafer

## Setup

Install [Hatch](https://hatch.pypa.io/) 1.18 or newer. It manages every environment,
so there is no virtual environment to create or activate. Install the pre-commit hooks
with `hatch run pre-commit install`.

Changes must work on every Python version declared in `pyproject.toml`, on Linux and
macOS. Windows is not supported: `LoaferRunner` relies on `loop.add_signal_handler`.

## Project structure

- Application code lives in `src/loafer/` (the distribution is `olist-loafer`, the
  package is `loafer`):
  - `dispatchers.py` fetches messages from every route and dispatches them to a pool of
    workers. `managers.py` and `runners.py` run it in their own event loop, and are
    deprecated.
  - `routes.py`, `providers.py` and `message_translators.py` define the generic `Route`,
    `AbstractProvider` and `AbstractMessageTranslator`; `types.py` holds the shared type
    aliases and protocols.
  - `ext/aws/` integrates Amazon SQS and SNS through aiobotocore; `ext/sentry.py` is an
    error handler for the optional `sentry` extra. Never import `sentry_sdk` outside
    `ext/sentry.py`.
  - `_tracing.py` traces message processing and publishing with OpenTelemetry, for the
    optional `opentelemetry` extra, and does nothing without it. Never import
    `opentelemetry` outside `_tracing.py`, and guard uses of the semantic convention
    names it re-exports with `_tracing.ENABLED`.
  - `_compat.py` centralizes version-dependent imports (`override`, `deprecated`).
- Tests live in `tests/`, mirroring the layout of `src/loafer/`.
- `docs/` holds the Sphinx documentation.

## Checks

CI runs all of these:

```console
hatch test                            # current Python
hatch test tests/test_routes.py       # a single file
hatch test --all                      # every supported Python
hatch check code                      # Ruff lint
hatch check fmt                       # Ruff formatting
hatch check types                     # Pyrefly and mypy, strict mode
hatch run deptry .                    # dependency declarations
```

## Tests

Every behavior change needs tests:

- Name test files `test_<module>.py` after the module they cover, and keep the tests in
  the same order as the source file.
- Mark coroutine tests with `pytest.mark.asyncio`.
- Never call AWS: use the mocked clients and sessions in `tests/ext/aws/conftest.py`.

## Conventions

- Preserve strict typing and the existing type annotations.
- Follow the Ruff configuration, including the 120-character line limit.
- Handlers and error handlers may be synchronous or asynchronous; `Route` wraps them with
  `asyncio_extensions.asyncify`. Keep both kinds working.
- A handler returns `True` to acknowledge (delete) the message and `False` to leave it in
  the provider; raising `DeleteMessage` also acknowledges it.
- Import `override` and `deprecated` from `loafer._compat`.
- Public APIs that are moved or removed keep a deprecated alias, decorated with
  `@deprecated` or emitting a `DeprecationWarning`, until the next major release.

## GitHub Actions

- Every action used in `.github/workflows/` (and local `action.yml` files) is pinned by
  `.github/workflows/actions.lock`, managed by the `gh actions-lock` extension.
- After editing a workflow or `action.yml`, run `gh actions-lock` and commit the lockfile in
  the same change. Never edit `actions.lock` by hand.
- Check with `gh actions-lock --verify` (read-only). If a tag moved upstream, investigate
  before running `gh actions-lock --relock`; never use `--accept-moved` without confirming
  why the commit disappeared.
- New workflows must declare minimal `permissions` and use `persist-credentials: false` on
  `actions/checkout`.

## Documentation

- Update `README.md` and the pages in `docs/` when a change affects documented behavior,
  public APIs, configuration, installation, or usage.
- Add user-visible changes to the `[Unreleased]` section of `CHANGELOG.md`.

## Pull requests

Keep them small and focused. Describe what changed and why, how it was tested, and any breaking changes or actions
required from users.

## Issues

Include the olist-loafer, Python, aiobotocore and, if relevant, sentry-sdk versions, steps
to reproduce, the expected and observed behavior, and any traceback. Leave out AWS
credentials, queue URLs, message contents, and other private data.
