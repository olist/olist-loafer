from unittest import mock

import pytest

from loafer import _tracing
from loafer.ext.aws.bases import BaseSNSClient, BaseSQSClient


@pytest.fixture
def base_sqs_client():
    return BaseSQSClient()


@pytest.mark.asyncio
async def test_get_queue_url(mock_boto_session_sqs, boto_client_sqs, base_sqs_client):
    with mock_boto_session_sqs as mock_sqs:
        queue_url = await base_sqs_client.get_queue_url("queue-name")
        assert queue_url.startswith("https://")
        assert queue_url.endswith("queue-name")

        assert mock_sqs.called
        assert boto_client_sqs.get_queue_url.called
        assert boto_client_sqs.get_queue_url.call_args == mock.call(QueueName="queue-name")


@pytest.mark.asyncio
async def test_cache_get_queue_url(mock_boto_session_sqs, boto_client_sqs, base_sqs_client):
    with mock_boto_session_sqs:
        await base_sqs_client.get_queue_url("queue-name")
        queue_url = await base_sqs_client.get_queue_url("queue-name")
        assert queue_url.startswith("https://")
        assert queue_url.endswith("queue-name")
        assert boto_client_sqs.get_queue_url.call_count == 1


@pytest.mark.asyncio
async def test_get_queue_url_when_queue_name_is_url(mock_boto_session_sqs, boto_client_sqs, base_sqs_client):
    with mock_boto_session_sqs:
        queue_url = await base_sqs_client.get_queue_url("https://aws-whatever/queue-name")
        assert queue_url.startswith("https://")
        assert queue_url.endswith("queue-name")
        assert boto_client_sqs.get_queue_url.call_count == 0


@pytest.mark.asyncio
async def test_sqs_get_client(mock_boto_session_sqs, base_sqs_client, boto_client_sqs):
    with mock_boto_session_sqs as mock_session:
        async with base_sqs_client.get_client() as client:
            assert boto_client_sqs is client

        assert mock_session.called


@pytest.mark.asyncio
async def test_sqs_get_client_with_custom_client(mock_boto_session_sqs, boto_client_sqs):
    base_sqs_client = BaseSQSClient(client=boto_client_sqs)

    with mock_boto_session_sqs as mock_session:
        async with base_sqs_client.get_client() as client:
            assert boto_client_sqs is client

        mock_session.assert_not_called()


@pytest.fixture
def base_sns_client():
    return BaseSNSClient()


@pytest.mark.asyncio
async def test_sqs_trace_attributes(mock_boto_session_sqs, base_sqs_client):
    assert base_sqs_client._trace_attributes("queue-name") == {  # noqa: SLF001
        "messaging.system.name": "aws.sqs",
        "messaging.destination.name": "queue-name",
    }

    with mock_boto_session_sqs:
        queue_url = await base_sqs_client.get_queue_url("queue-name")

    assert base_sqs_client._trace_attributes("queue-name") == {  # noqa: SLF001
        "messaging.system.name": "aws.sqs",
        "messaging.destination.name": "queue-name",
        "aws.sqs.queue.url": queue_url,
    }


def test_sqs_trace_attributes_with_queue_url(base_sqs_client):
    queue_url = "https://sqs.us-east-1.amazonaws.com/123456789012/queue-name"

    assert base_sqs_client._trace_attributes(queue_url) == {  # noqa: SLF001
        "messaging.system.name": "aws.sqs",
        "messaging.destination.name": "queue-name",
        "aws.sqs.queue.url": queue_url,
    }


def test_sqs_trace_attributes_without_tracing(base_sqs_client, monkeypatch):
    monkeypatch.setattr(_tracing, "ENABLED", False)

    assert base_sqs_client._trace_attributes("queue-name") == {}  # noqa: SLF001


@pytest.mark.asyncio
async def test_get_topic_arn_using_topic_name(base_sns_client):
    arn = await base_sns_client.get_topic_arn("topic-name")
    assert arn == "arn:aws:sns:*:topic-name"


@pytest.mark.asyncio
@pytest.mark.parametrize("partition", ["aws-cn", "aws-us-gov"])
async def test_get_topic_arn_with_arn_of_other_partition(base_sns_client, partition):
    topic = f"arn:{partition}:sns:region:id:topic-name"
    assert await base_sns_client.get_topic_arn(topic) == topic


@pytest.mark.asyncio
async def test_cache_get_topic_arn_with_arn(base_sns_client):
    arn = await base_sns_client.get_topic_arn("arn:aws:sns:whatever:topic-name")
    assert arn == "arn:aws:sns:whatever:topic-name"


@pytest.mark.asyncio
async def test_sns_get_client(mock_boto_session_sns, base_sns_client, boto_client_sns):
    with mock_boto_session_sns as mock_session:
        async with base_sns_client.get_client() as client:
            assert boto_client_sns is client
        assert mock_session.called


@pytest.mark.asyncio
async def test_sns_get_client_with_custom_client(mock_boto_session_sns, boto_client_sns):
    base_sns_client = BaseSNSClient(client=boto_client_sns)

    with mock_boto_session_sns as mock_session:
        async with base_sns_client.get_client() as client:
            assert boto_client_sns is client

    mock_session.assert_not_called()


def test_sns_trace_attributes(base_sns_client):
    assert base_sns_client._trace_attributes("arn:aws:sns:whatever:topic-name") == {  # noqa: SLF001
        "messaging.system.name": "aws.sns",
        "messaging.destination.name": "topic-name",
        "aws.sns.topic.arn": "arn:aws:sns:whatever:topic-name",
    }


def test_sns_trace_attributes_without_tracing(base_sns_client, monkeypatch):
    monkeypatch.setattr(_tracing, "ENABLED", False)

    assert base_sns_client._trace_attributes("arn:aws:sns:whatever:topic-name") == {}  # noqa: SLF001
