import json
from unittest import mock

import pytest
from botocore.exceptions import BotoCoreError, ClientError

from loafer import _tracing
from loafer.exceptions import ProviderError
from loafer.ext.aws.providers import SQSProvider


@pytest.mark.asyncio
async def test_confirm_message(mock_boto_session_sqs, boto_client_sqs):
    with mock_boto_session_sqs:
        provider = SQSProvider("queue-name")
        message = {"ReceiptHandle": "message-receipt-handle"}
        await provider.confirm_message(message)

        assert boto_client_sqs.delete_message.call_args == mock.call(
            QueueUrl=await provider.get_queue_url("queue-name"), ReceiptHandle="message-receipt-handle"
        )


@pytest.mark.asyncio
async def test_confirm_message_unknown_error(mock_boto_session_sqs, boto_client_sqs):
    error = ClientError(error_response={"ResponseMetadata": {"HTTPStatusCode": 400}}, operation_name="whatever")
    boto_client_sqs.delete_message.side_effect = error
    with mock_boto_session_sqs:
        provider = SQSProvider("queue-name")
        message = {"ReceiptHandle": "message-receipt-handle-not-found"}
        with pytest.raises(ClientError):
            await provider.confirm_message(message)


@pytest.mark.asyncio
async def test_fetch_messages(mock_boto_session_sqs, boto_client_sqs):
    options = {"WaitTimeSeconds": 5, "MaxNumberOfMessages": 10}
    with mock_boto_session_sqs:
        provider = SQSProvider("queue-name", options=options)
        messages = await provider.fetch_messages()

        assert len(messages) == 1
        assert messages[0]["Body"] == "test"

        assert boto_client_sqs.receive_message.call_args == mock.call(
            QueueUrl=await provider.get_queue_url("queue-name"),
            WaitTimeSeconds=options.get("WaitTimeSeconds"),
            MaxNumberOfMessages=options.get("MaxNumberOfMessages"),
            MessageAttributeNames=["baggage", "traceparent", "tracestate"],
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["tenant", "traceparent"], ["tenant", "traceparent", "baggage", "tracestate"]),
        (["All"], ["All"]),
        ([".*"], [".*"]),
    ],
)
async def test_fetch_messages_keeps_message_attribute_names(mock_boto_session_sqs, boto_client_sqs, names, expected):
    with mock_boto_session_sqs:
        provider = SQSProvider("queue-name", options={"MessageAttributeNames": names})
        await provider.fetch_messages()

        assert boto_client_sqs.receive_message.call_args == mock.call(
            QueueUrl=await provider.get_queue_url("queue-name"), MessageAttributeNames=expected
        )


@pytest.mark.asyncio
async def test_fetch_messages_without_tracing(mock_boto_session_sqs, boto_client_sqs, monkeypatch):
    monkeypatch.setattr(_tracing, "ENABLED", False)
    with mock_boto_session_sqs:
        provider = SQSProvider("queue-name")
        await provider.fetch_messages()

        assert boto_client_sqs.receive_message.call_args == mock.call(
            QueueUrl=await provider.get_queue_url("queue-name")
        )


@pytest.mark.asyncio
async def test_fetch_messages_returns_empty(mock_boto_session_sqs, boto_client_sqs):
    options = {"WaitTimeSeconds": 5, "MaxNumberOfMessages": 10}
    boto_client_sqs.receive_message.return_value = {"Messages": []}
    with mock_boto_session_sqs:
        provider = SQSProvider("queue-name", options=options)
        messages = await provider.fetch_messages()

        assert messages == []

        assert boto_client_sqs.receive_message.call_args == mock.call(
            QueueUrl=await provider.get_queue_url("queue-name"),
            WaitTimeSeconds=options.get("WaitTimeSeconds"),
            MaxNumberOfMessages=options.get("MaxNumberOfMessages"),
            MessageAttributeNames=["baggage", "traceparent", "tracestate"],
        )


@pytest.mark.asyncio
async def test_fetch_messages_with_client_error(mock_boto_session_sqs, boto_client_sqs):
    with mock_boto_session_sqs:
        error = ClientError(error_response={"Error": {"Message": "unknown"}}, operation_name="whatever")
        boto_client_sqs.receive_message.side_effect = error

        provider = SQSProvider("queue-name")
        with pytest.raises(ProviderError):
            await provider.fetch_messages()


@pytest.mark.asyncio
async def test_fetch_messages_with_botocoreerror(mock_boto_session_sqs, boto_client_sqs):
    with mock_boto_session_sqs:
        error = BotoCoreError()
        boto_client_sqs.receive_message.side_effect = error

        provider = SQSProvider("queue-name")
        with pytest.raises(ProviderError):
            await provider.fetch_messages()


@pytest.mark.asyncio
async def test_trace_attributes(mock_boto_session_sqs):
    with mock_boto_session_sqs:
        provider = SQSProvider("queue-name")
        await provider.fetch_messages()

    assert provider.trace_attributes({"MessageId": "message-id", "Body": "test"}) == {
        "messaging.system.name": "aws.sqs",
        "messaging.destination.name": "queue-name",
        "messaging.message.id": "message-id",
        "aws.sqs.queue.url": "https://sqs.us-east-1.amazonaws.com/123456789012/queue-name",
    }


def test_trace_attributes_with_queue_url():
    queue_url = "https://sqs.us-east-1.amazonaws.com/123456789012/queue-name"
    provider = SQSProvider(queue_url, client=mock.Mock())

    assert provider.trace_attributes({"Body": "test"}) == {
        "messaging.system.name": "aws.sqs",
        "messaging.destination.name": "queue-name",
        "aws.sqs.queue.url": queue_url,
    }


def test_trace_attributes_without_tracing(monkeypatch):
    monkeypatch.setattr(_tracing, "ENABLED", False)
    provider = SQSProvider("queue-name", client=mock.Mock())

    assert provider.trace_attributes({"MessageId": "message-id"}) == {}


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ({"Body": "test"}, {}),
        (
            {
                "Body": "test",
                "MessageAttributes": {
                    "traceparent": {"DataType": "String", "StringValue": "trace-parent"},
                    "binary": {"DataType": "Binary", "BinaryValue": b"value"},
                },
            },
            {"traceparent": "trace-parent"},
        ),
        (
            {
                "Body": json.dumps(
                    {
                        "Type": "Notification",
                        "Message": "test",
                        "MessageAttributes": {
                            "traceparent": {"Type": "String", "Value": "trace-parent"},
                            "binary": {"Type": "Binary", "Value": None},
                        },
                    }
                )
            },
            {"traceparent": "trace-parent"},
        ),
        ({"Body": json.dumps({"MessageAttributes": {"traceparent": {"Type": "String", "Value": "body"}}})}, {}),
        ({"Body": json.dumps(["MessageAttributes"])}, {}),
        ({"Body": 'not json "MessageAttributes"'}, {}),
        ({"Body": "[" * 200_000 + '"MessageAttributes"'}, {}),
        ({"Body": json.dumps({"Type": "Notification", "MessageAttributes": "invalid"})}, {}),
    ],
)
def test_trace_carrier(message, expected):
    provider = SQSProvider("queue-name", client=mock.Mock())

    assert provider.trace_carrier(message) == expected
