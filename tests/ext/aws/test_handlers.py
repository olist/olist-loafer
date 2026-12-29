import json
from unittest import mock

import pytest
from opentelemetry import trace

from loafer import _tracing
from loafer.ext.aws.handlers import SNSHandler, SQSHandler

# SQSHandler


@pytest.mark.asyncio
@pytest.mark.parametrize("encoder", [json.dumps, str])
async def test_sqs_handler_publish(mock_boto_session_sqs, boto_client_sqs, encoder):
    handler = SQSHandler("queue-name")
    with mock_boto_session_sqs as mock_sqs:
        retval = await handler.publish("message", encoder=encoder)
        assert retval

        assert mock_sqs.called
        assert boto_client_sqs.send_message.called
        assert boto_client_sqs.send_message.call_args == mock.call(
            QueueUrl=await handler.get_queue_url("queue-name"),
            MessageBody=encoder("message"),
            MessageAttributes=mock.ANY,
        )


@pytest.mark.asyncio
async def test_sqs_handler_publish_without_encoder(mock_boto_session_sqs, boto_client_sqs):
    handler = SQSHandler("queue-name")
    with mock_boto_session_sqs as mock_sqs:
        retval = await handler.publish("message", encoder=None)
        assert retval

        assert mock_sqs.called
        assert boto_client_sqs.send_message.called
        assert boto_client_sqs.send_message.call_args == mock.call(
            QueueUrl=await handler.get_queue_url("queue-name"), MessageBody="message", MessageAttributes=mock.ANY
        )


@pytest.mark.asyncio
async def test_sqs_handler_publish_traced(mock_boto_session_sqs, boto_client_sqs, span_exporter):
    handler = SQSHandler("queue-name")
    with mock_boto_session_sqs:
        await handler.publish("message")

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "send queue-name"
    assert span.kind is trace.SpanKind.PRODUCER
    assert span.attributes == {
        "messaging.operation.name": "send",
        "messaging.operation.type": "send",
        "messaging.system.name": "aws.sqs",
        "messaging.destination.name": "queue-name",
        "messaging.message.id": "uuid",
        "aws.sqs.queue.url": "https://sqs.us-east-1.amazonaws.com/123456789012/queue-name",
    }
    attributes = boto_client_sqs.send_message.call_args.kwargs["MessageAttributes"]
    assert attributes == {"traceparent": {"DataType": "String", "StringValue": mock.ANY}}
    traceparent = attributes["traceparent"]["StringValue"]
    assert traceparent.startswith(f"00-{span.context.trace_id:032x}-{span.context.span_id:016x}-")


@pytest.mark.asyncio
async def test_sqs_handler_publish_with_too_many_trace_fields(mock_boto_session_sqs, boto_client_sqs):
    carrier = {f"field-{number}": "value" for number in range(11)}
    handler = SQSHandler("queue-name")
    with mock_boto_session_sqs, mock.patch.object(_tracing, "send_span") as send_span:
        send_span.return_value.__enter__.return_value = carrier
        assert await handler.publish("message")

        assert boto_client_sqs.send_message.call_args == mock.call(
            QueueUrl=await handler.get_queue_url("queue-name"), MessageBody='"message"'
        )


@pytest.mark.asyncio
async def test_sqs_handler_publish_without_tracing(mock_boto_session_sqs, boto_client_sqs, monkeypatch):
    monkeypatch.setattr(_tracing, "ENABLED", False)
    handler = SQSHandler("queue-name")
    with mock_boto_session_sqs:
        assert await handler.publish("message")

        assert boto_client_sqs.send_message.call_args == mock.call(
            QueueUrl=await handler.get_queue_url("queue-name"), MessageBody='"message"'
        )


@pytest.mark.asyncio
async def test_sqs_handler_publish_returns_the_client_response(boto_client_sqs):
    boto_client_sqs.send_message.return_value = True
    handler = SQSHandler("https://sqs.us-east-1.amazonaws.com/123456789012/queue-name", client=boto_client_sqs)

    assert await handler.publish("message") is True


@pytest.mark.asyncio
async def test_sqs_handler_publish_without_queue_name():
    handler = SQSHandler()
    with pytest.raises(ValueError, match="missing queue_name attribute"):
        await handler.publish("wrong")


@pytest.mark.asyncio
async def test_sqs_handler_hadle():
    handler = SQSHandler("foobar")
    handler.publish = mock.AsyncMock()
    await handler.handle("message", "metadata")
    assert handler.publish.called
    handler.publish.assert_called_once_with("message")


# SNSHandler


@pytest.mark.asyncio
@pytest.mark.parametrize("encoder", [json.dumps, str])
async def test_sns_handler_publisher(mock_boto_session_sns, boto_client_sns, encoder):
    handler = SNSHandler("arn:aws:sns:whatever:topic-name")
    with mock_boto_session_sns as mock_sns:
        retval = await handler.publish("message", encoder=encoder)
        assert retval

        assert mock_sns.called
        assert boto_client_sns.publish.called
        assert boto_client_sns.publish.call_args == mock.call(
            TopicArn="arn:aws:sns:whatever:topic-name",
            MessageStructure="json",
            Message=json.dumps({"default": encoder("message")}),
            MessageAttributes=mock.ANY,
        )


@pytest.mark.asyncio
async def test_sns_handler_publisher_without_encoder(mock_boto_session_sns, boto_client_sns):
    handler = SNSHandler("arn:aws:sns:whatever:topic-name")
    with mock_boto_session_sns as mock_sns:
        retval = await handler.publish("message", encoder=None)
        assert retval

        assert mock_sns.called
        assert boto_client_sns.publish.called
        assert boto_client_sns.publish.call_args == mock.call(
            TopicArn="arn:aws:sns:whatever:topic-name",
            MessageStructure="json",
            Message=json.dumps({"default": "message"}),
            MessageAttributes=mock.ANY,
        )


@pytest.mark.asyncio
async def test_sns_handler_publish_traced(mock_boto_session_sns, boto_client_sns, span_exporter):
    handler = SNSHandler("arn:aws:sns:whatever:topic-name")
    with mock_boto_session_sns:
        await handler.publish("message")

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "publish topic-name"
    assert span.kind is trace.SpanKind.PRODUCER
    assert span.attributes == {
        "messaging.operation.name": "publish",
        "messaging.operation.type": "send",
        "messaging.system.name": "aws.sns",
        "messaging.destination.name": "topic-name",
        "messaging.message.id": "uuid",
        "aws.sns.topic.arn": "arn:aws:sns:whatever:topic-name",
    }
    attributes = boto_client_sns.publish.call_args.kwargs["MessageAttributes"]
    assert attributes == {"traceparent": {"DataType": "String", "StringValue": mock.ANY}}
    traceparent = attributes["traceparent"]["StringValue"]
    assert traceparent.startswith(f"00-{span.context.trace_id:032x}-{span.context.span_id:016x}-")


@pytest.mark.asyncio
async def test_sns_handler_publish_without_tracing(mock_boto_session_sns, boto_client_sns, monkeypatch):
    monkeypatch.setattr(_tracing, "ENABLED", False)
    handler = SNSHandler("arn:aws:sns:whatever:topic-name")
    with mock_boto_session_sns:
        assert await handler.publish("message")

    assert boto_client_sns.publish.call_args == mock.call(
        TopicArn="arn:aws:sns:whatever:topic-name",
        MessageStructure="json",
        Message=json.dumps({"default": '"message"'}),
    )


@pytest.mark.asyncio
async def test_sns_handler_publish_returns_the_client_response(boto_client_sns):
    boto_client_sns.publish.return_value = True
    handler = SNSHandler("arn:aws:sns:whatever:topic-name", client=boto_client_sns)

    assert await handler.publish("message") is True


@pytest.mark.asyncio
async def test_sns_handler_publish_without_topic():
    handler = SNSHandler()
    with pytest.raises(ValueError, match="missing topic attribute"):
        await handler.publish("wrong")


@pytest.mark.asyncio
async def test_sns_handler_hadle():
    handler = SNSHandler("foobar")
    handler.publish = mock.AsyncMock()
    await handler.handle("message", "metadata")
    assert handler.publish.called
    handler.publish.assert_called_once_with("message")
