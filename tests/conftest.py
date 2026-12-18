import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from loafer.providers import AbstractProvider


@pytest.fixture(scope="session", autouse=True)
def _span_exporter():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return exporter


@pytest.fixture
def span_exporter(_span_exporter):
    _span_exporter.clear()
    return _span_exporter


@pytest.fixture
def dummy_handler():
    def handler(message, *args):  # noqa: ARG001
        msg = "I should not be called"
        raise AssertionError(msg)

    return handler


@pytest.fixture
def dummy_provider():
    class Dummy(AbstractProvider):
        async def fetch_messages(self):
            msg = "I should not be called"
            raise AssertionError(msg)

        async def confirm_message(self):
            msg = "I should not be called"
            raise AssertionError(msg)

        async def message_not_processed(self):
            msg = "I should not be called"
            raise AssertionError(msg)

        def stop(self):
            msg = "I should not be called"
            raise AssertionError(msg)

    return Dummy()
