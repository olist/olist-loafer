"""OpenTelemetry tracing, following the messaging semantic conventions.

Everything here does nothing unless the packages of the ``opentelemetry`` extra can be imported, in a release
that has every attribute used here.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from contextlib import contextmanager
from typing import TYPE_CHECKING

try:
    from opentelemetry import context, propagate, trace

    # The messaging conventions are not stable yet, so their attributes are only in the incubating modules.
    # Importing every name used makes an older release, without some of them, leave the tracing disabled.
    from opentelemetry.semconv._incubating.attributes.aws_attributes import AWS_SNS_TOPIC_ARN, AWS_SQS_QUEUE_URL
    from opentelemetry.semconv._incubating.attributes.messaging_attributes import (
        MESSAGING_DESTINATION_NAME,
        MESSAGING_MESSAGE_ID,
        MESSAGING_OPERATION_NAME,
        MESSAGING_OPERATION_TYPE,
        MESSAGING_SYSTEM_NAME,
        MessagingOperationTypeValues,
        MessagingSystemNameValues,
    )
    from opentelemetry.semconv.attributes.error_attributes import ERROR_TYPE
except ImportError:  # no cov
    ENABLED = False
else:
    ENABLED = True

if TYPE_CHECKING:
    from collections.abc import Generator

    from .routes import Route
    from .types import Message, SpanAttributes

# Besides ENABLED, these names only exist when the tracing is enabled.
__all__ = [
    "AWS_SNS_TOPIC_ARN",
    "AWS_SQS_QUEUE_URL",
    "ENABLED",
    "MESSAGING_DESTINATION_NAME",
    "MESSAGING_MESSAGE_ID",
    "MESSAGING_SYSTEM_NAME",
    "MessagingSystemNameValues",
]

logger: logging.Logger = logging.getLogger(__name__)

_TRACER_NAME = "loafer"


def propagation_fields() -> list[str]:
    """Return the names of the fields that carry the trace context in a message."""
    if not ENABLED:
        return []

    return sorted(propagate.get_global_textmap().fields)


def record_error(exc: BaseException) -> None:
    """Mark the current span as failed by *exc*."""
    if not ENABLED:
        return

    span = trace.get_current_span()
    if not span.is_recording():
        return

    exc_type = type(exc)
    module = exc_type.__module__
    name = exc_type.__qualname__
    span.set_attribute(ERROR_TYPE, name if module == "builtins" else f"{module}.{name}")
    # An exception that cannot be described, such as one whose __str__ raises, still fails the span.
    try:
        span.record_exception(exc)
        description = str(exc)
    except Exception:
        logger.exception("error recording the exception in the span")
        description = None
    span.set_status(trace.Status(trace.StatusCode.ERROR, description))


def set_message_id(response: object) -> None:
    """Set the id of the message on the current span, from the *response* to its publishing."""
    if not ENABLED or not isinstance(response, Mapping):
        return

    message_id = response.get("MessageId")
    if isinstance(message_id, str):
        trace.get_current_span().set_attribute(MESSAGING_MESSAGE_ID, message_id)


@contextmanager
def process_span(route: Route, message: Message) -> Generator[None]:
    """Trace the processing of *message*, as a child of the span that created it."""
    if not ENABLED or not message:
        yield
        return

    provider = route.provider
    attributes: dict[str, str | bool | int | float] = {
        MESSAGING_OPERATION_NAME: "process",
        MESSAGING_OPERATION_TYPE: MessagingOperationTypeValues.PROCESS.value,
    }
    # A message that cannot be described is still processed, in a span of its own trace.
    try:
        attributes.update(provider.trace_attributes(message))
        parent = propagate.extract(provider.trace_carrier(message))
    except Exception:
        logger.exception("error reading the trace context of the message, provider=%r", provider)
        parent = context.get_current()
    destination = attributes.get(MESSAGING_DESTINATION_NAME, route.name)

    creation = trace.get_current_span(parent).get_span_context()
    # Attach the extracted context, so that the handler also sees its baggage.
    token = context.attach(parent)
    try:
        with trace.get_tracer(_TRACER_NAME).start_as_current_span(
            f"process {destination}",
            kind=trace.SpanKind.CONSUMER,
            attributes=attributes,
            links=[trace.Link(creation)] if creation.is_valid else None,
            record_exception=False,
            set_status_on_exception=False,
        ):
            try:
                yield
            except BaseException as exc:
                record_error(exc)
                raise
    finally:
        context.detach(token)


@contextmanager
def send_span(operation: str, attributes: SpanAttributes) -> Generator[dict[str, str]]:
    """Trace the publishing of a message, yielding the trace context to send with it.

    *attributes* must have the ``messaging.destination.name``.
    """
    carrier: dict[str, str] = {}
    if not ENABLED:
        yield carrier
        return

    with trace.get_tracer(_TRACER_NAME).start_as_current_span(
        f"{operation} {attributes[MESSAGING_DESTINATION_NAME]}",
        kind=trace.SpanKind.PRODUCER,
        attributes={
            MESSAGING_OPERATION_NAME: operation,
            MESSAGING_OPERATION_TYPE: MessagingOperationTypeValues.SEND.value,
            **attributes,
        },
        record_exception=False,
        set_status_on_exception=False,
    ):
        injected: dict[str, str] = {}
        propagate.inject(injected)
        # Some propagators also write one header per baggage entry, which the consumers do not ask for.
        fields = propagate.get_global_textmap().fields
        carrier.update({name: value for name, value in injected.items() if name in fields})
        try:
            yield carrier
        except BaseException as exc:
            record_error(exc)
            raise
