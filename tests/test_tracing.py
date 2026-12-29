import asyncio

import pytest
from opentelemetry import baggage, propagate, trace
from opentelemetry.propagators.textmap import TextMapPropagator

from loafer import _tracing
from loafer.dispatchers import LoaferDispatcher
from loafer.exceptions import DeleteMessage
from loafer.providers import AbstractProvider
from loafer.routes import Route

TRACE_ID = 0x0AF7651916CD43DD8448EB211C80319C
SPAN_ID = 0x00F067AA0BA902B7
TRACEPARENT = f"00-{TRACE_ID:032x}-{SPAN_ID:016x}-01"


class Provider(AbstractProvider):
    def __init__(self, messages, attributes=None):
        self.messages = messages
        self.attributes = attributes or {}
        self.confirmed = []

    async def fetch_messages(self):
        return self.messages

    async def confirm_message(self, message):
        self.confirmed.append(message)

    def trace_attributes(self, message):
        return {**self.attributes, "messaging.message.id": message["id"]}

    def trace_carrier(self, message):
        return message.get("headers", {})


async def _dispatch(handler, messages, **kwargs):
    provider = Provider(messages, **kwargs)
    route = Route(provider, handler=handler, name="route-name")
    await LoaferDispatcher([route]).dispatch_providers(forever=False)
    return provider


def test_propagation_fields():
    assert _tracing.propagation_fields() == ["baggage", "traceparent", "tracestate"]


def test_propagation_fields_disabled(monkeypatch):
    monkeypatch.setattr(_tracing, "ENABLED", False)

    assert _tracing.propagation_fields() == []


def test_record_error_without_span(span_exporter):
    _tracing.record_error(ValueError("boom"))

    assert span_exporter.get_finished_spans() == ()


@pytest.mark.asyncio
async def test_process_span(span_exporter):
    seen = []

    async def handler(message, metadata):  # noqa: ARG001
        seen.append(trace.get_current_span().get_span_context())
        return True

    attributes = {"messaging.system.name": "aws.sqs", "messaging.destination.name": "queue-name"}
    provider = await _dispatch(handler, [{"id": "message-id"}], attributes=attributes)

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "process queue-name"
    assert span.kind is trace.SpanKind.CONSUMER
    assert span.attributes == {
        "messaging.operation.name": "process",
        "messaging.operation.type": "process",
        "messaging.system.name": "aws.sqs",
        "messaging.destination.name": "queue-name",
        "messaging.message.id": "message-id",
    }
    assert span.parent is None
    assert span.links == ()
    assert span.status.status_code is trace.StatusCode.UNSET
    assert seen == [span.get_span_context()]
    assert provider.confirmed == [{"id": "message-id"}]


@pytest.mark.asyncio
async def test_process_span_named_after_route(span_exporter):
    await _dispatch(lambda *_: True, [{"id": "message-id"}])

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "process route-name"


@pytest.mark.asyncio
async def test_process_span_continues_the_producer_trace(span_exporter):
    seen = []

    def handler(message, metadata):  # noqa: ARG001
        seen.append((trace.get_current_span().get_span_context(), baggage.get_baggage("tenant")))
        return True

    message = {"id": "message-id", "headers": {"traceparent": TRACEPARENT, "baggage": "tenant=olist"}}
    await _dispatch(handler, [message])

    (span,) = span_exporter.get_finished_spans()
    assert span.context.trace_id == TRACE_ID
    assert span.parent.span_id == SPAN_ID
    assert [(link.context.trace_id, link.context.span_id) for link in span.links] == [(TRACE_ID, SPAN_ID)]
    assert seen == [(span.get_span_context(), "olist")]


@pytest.mark.asyncio
async def test_process_span_provider_error(span_exporter):
    # The message has no "id", which Provider.trace_attributes requires
    provider = await _dispatch(lambda *_: True, [{"headers": {"traceparent": TRACEPARENT}}])

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "process route-name"
    assert span.parent is None
    assert span.status.status_code is trace.StatusCode.UNSET
    assert provider.confirmed == [{"headers": {"traceparent": TRACEPARENT}}]


@pytest.mark.asyncio
async def test_process_span_one_trace_per_message(span_exporter):
    await _dispatch(lambda *_: True, [{"id": "first"}, {"id": "second"}])

    spans = span_exporter.get_finished_spans()
    assert sorted(span.attributes["messaging.message.id"] for span in spans) == ["first", "second"]
    assert len({span.context.trace_id for span in spans}) == len(spans)


@pytest.mark.asyncio
async def test_process_span_handler_error(span_exporter):
    class HandlerError(Exception):
        pass

    def handler(message, metadata):  # noqa: ARG001
        msg = "boom"
        raise HandlerError(msg)

    await _dispatch(handler, [{"id": "message-id"}])

    (span,) = span_exporter.get_finished_spans()
    assert span.attributes["error.type"] == f"{HandlerError.__module__}.{HandlerError.__qualname__}"
    assert span.status.status_code is trace.StatusCode.ERROR
    assert span.status.description == "boom"
    assert [event.name for event in span.events] == ["exception"]


@pytest.mark.asyncio
async def test_process_span_builtin_error(span_exporter):
    def handler(message, metadata):  # noqa: ARG001
        msg = "boom"
        raise ValueError(msg)

    await _dispatch(handler, [{"id": "message-id"}])

    (span,) = span_exporter.get_finished_spans()
    assert span.attributes["error.type"] == "ValueError"


@pytest.mark.asyncio
async def test_process_span_error_without_description(span_exporter):
    class HandlerError(Exception):
        def __str__(self):
            msg = "no description"
            raise RuntimeError(msg)

    def handler(message, metadata):  # noqa: ARG001
        raise HandlerError

    errors = []

    def error_handler(exc_info, message):  # noqa: ARG001
        errors.append(exc_info[0])
        return True

    provider = Provider([{"id": "message-id"}])
    route = Route(provider, handler=handler, error_handler=error_handler)
    await LoaferDispatcher([route]).dispatch_providers(forever=False)

    (span,) = span_exporter.get_finished_spans()
    assert span.attributes["error.type"] == f"{HandlerError.__module__}.{HandlerError.__qualname__}"
    assert span.status.status_code is trace.StatusCode.ERROR
    assert errors == [HandlerError]
    assert provider.confirmed == [{"id": "message-id"}]


@pytest.mark.asyncio
async def test_process_span_delete_message_is_not_an_error(span_exporter):
    def handler(message, metadata):  # noqa: ARG001
        raise DeleteMessage

    await _dispatch(handler, [{"id": "message-id"}])

    (span,) = span_exporter.get_finished_spans()
    assert "error.type" not in span.attributes
    assert span.status.status_code is trace.StatusCode.UNSET


@pytest.mark.asyncio
async def test_process_span_cancelled(span_exporter):
    async def handler(message, metadata):  # noqa: ARG001
        await asyncio.Future()

    provider = Provider([{"id": "message-id"}])
    route = Route(provider, handler=handler)
    await LoaferDispatcher([route], worker_timeout=0.01).dispatch_providers(forever=False)

    (span,) = span_exporter.get_finished_spans()
    assert span.attributes["error.type"] == "asyncio.exceptions.CancelledError"
    assert span.status.status_code is trace.StatusCode.ERROR


@pytest.mark.asyncio
async def test_process_span_disabled(span_exporter, monkeypatch):
    monkeypatch.setattr(_tracing, "ENABLED", False)

    provider = await _dispatch(lambda *_: True, [{"id": "message-id"}])

    assert span_exporter.get_finished_spans() == ()
    assert provider.confirmed == [{"id": "message-id"}]


def test_send_span(span_exporter):
    attributes = {"messaging.system.name": "aws.sqs", "messaging.destination.name": "queue-name"}
    with _tracing.send_span("send", attributes) as carrier:
        _tracing.set_message_id({"MessageId": "message-id"})

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "send queue-name"
    assert span.kind is trace.SpanKind.PRODUCER
    assert span.attributes == {
        "messaging.operation.name": "send",
        "messaging.operation.type": "send",
        "messaging.system.name": "aws.sqs",
        "messaging.destination.name": "queue-name",
        "messaging.message.id": "message-id",
    }
    assert carrier["traceparent"].startswith(f"00-{span.context.trace_id:032x}-{span.context.span_id:016x}-")


@pytest.mark.parametrize("response", [True, None, {}, {"MessageId": None}])
def test_send_span_without_message_id(span_exporter, response):
    with _tracing.send_span("send", {"messaging.destination.name": "queue-name"}):
        _tracing.set_message_id(response)

    (span,) = span_exporter.get_finished_spans()
    assert "messaging.message.id" not in span.attributes


def test_send_span_only_sends_the_propagation_fields(monkeypatch):
    class Propagator(TextMapPropagator):
        fields = frozenset({"traceparent"})

        def extract(self, carrier, context=None, getter=None):  # noqa: ARG002
            return context

        def inject(self, carrier, context=None, setter=None):  # noqa: ARG002
            carrier["traceparent"] = "trace-parent"
            carrier["baggage-tenant"] = "olist"

    monkeypatch.setattr(propagate, "get_global_textmap", Propagator)
    monkeypatch.setattr(propagate, "inject", Propagator().inject)

    with _tracing.send_span("send", {"messaging.destination.name": "queue-name"}) as carrier:
        pass

    assert carrier == {"traceparent": "trace-parent"}


def test_send_span_error(span_exporter):
    def send():
        with _tracing.send_span("send", {"messaging.destination.name": "queue-name"}):
            msg = "boom"
            raise ValueError(msg)

    with pytest.raises(ValueError, match="boom"):
        send()

    (span,) = span_exporter.get_finished_spans()
    assert span.attributes["error.type"] == "ValueError"
    assert span.status.status_code is trace.StatusCode.ERROR


def test_send_span_disabled(span_exporter, monkeypatch):
    monkeypatch.setattr(_tracing, "ENABLED", False)

    with _tracing.send_span("send", {"messaging.destination.name": "queue-name"}) as carrier:
        _tracing.set_message_id({"MessageId": "message-id"})

    assert carrier == {}
    assert span_exporter.get_finished_spans() == ()
