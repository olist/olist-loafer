from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, Unpack, overload

from loafer import _tracing

from .bases import BaseSNSClient, BaseSQSClient, ClientOptions

if TYPE_CHECKING:
    from collections.abc import Callable

    from types_aiobotocore_sns import Client as SNSClient
    from types_aiobotocore_sns.type_defs import PublishResponseTypeDef
    from types_aiobotocore_sqs import Client as SQSClient
    from types_aiobotocore_sqs.type_defs import MessageAttributeValueTypeDef, SendMessageResultTypeDef

    from loafer.types import Message, Metadata

logger = logging.getLogger(__name__)


# SQS and SNS reject a message with more attributes.
_MAX_MESSAGE_ATTRIBUTES = 10


def _message_attributes(carrier: dict[str, str]) -> dict[str, MessageAttributeValueTypeDef]:
    if len(carrier) > _MAX_MESSAGE_ATTRIBUTES:
        logger.warning("the trace context is not sent, it has more than %d fields", _MAX_MESSAGE_ATTRIBUTES)
        return {}

    return {name: {"DataType": "String", "StringValue": value} for name, value in carrier.items()}


class SQSHandler(BaseSQSClient):
    queue_name: str | None = None

    @overload
    def __init__(self, queue_name: str | None = None, *, client: SQSClient) -> None: ...

    @overload
    def __init__(self, queue_name: str | None = None, **client_options: Unpack[ClientOptions]) -> None: ...

    def __init__(self, queue_name: str | None = None, **kwargs: Any):
        self.queue_name = queue_name or self.queue_name
        super().__init__(**kwargs)

    def __str__(self) -> str:
        return f"<{type(self).__name__}: {self.queue_name}>"

    async def publish(
        self, message: Message, encoder: Callable[[Message], str] | None = json.dumps
    ) -> SendMessageResultTypeDef:
        if not self.queue_name:
            msg = f"{type(self).__name__}: missing queue_name attribute"
            raise ValueError(msg)

        if encoder:
            message = encoder(message)

        logger.debug("publishing, queue=%s, message=%s", self.queue_name, message)

        queue_url = await self.get_queue_url(self.queue_name)
        with _tracing.send_span("send", self._trace_attributes(self.queue_name)) as carrier:
            attributes = _message_attributes(carrier)
            response: SendMessageResultTypeDef
            async with self.get_client() as client:
                if attributes:
                    response = await client.send_message(
                        QueueUrl=queue_url, MessageBody=message, MessageAttributes=attributes
                    )
                else:
                    response = await client.send_message(QueueUrl=queue_url, MessageBody=message)

            _tracing.set_message_id(response)
            return response

    async def handle(self, message: Message, metadata: Metadata) -> bool:  # noqa: ARG002
        return bool(await self.publish(message))


class SNSHandler(BaseSNSClient):
    topic: str | None = None

    @overload
    def __init__(self, topic: str | None = None, *, client: SNSClient) -> None: ...

    @overload
    def __init__(self, topic: str | None = None, **client_options: Unpack[ClientOptions]) -> None: ...

    def __init__(self, topic: str | None = None, **kwargs: Any):
        self.topic = topic or self.topic
        super().__init__(**kwargs)

    def __str__(self) -> str:
        return f"<{type(self).__name__}: {self.topic}>"

    async def publish(
        self, message: Message, encoder: Callable[[Message], str] | None = json.dumps
    ) -> PublishResponseTypeDef:
        if not self.topic:
            msg = f"{type(self).__name__}: missing topic attribute"
            raise ValueError(msg)

        if encoder:
            message = encoder(message)

        topic_arn = await self.get_topic_arn(self.topic)
        logger.debug("publishing, topic=%s, message=%s", topic_arn, message)

        msg = json.dumps({"default": message})
        with _tracing.send_span("publish", self._trace_attributes(topic_arn)) as carrier:
            attributes = _message_attributes(carrier)
            response: PublishResponseTypeDef
            async with self.get_client() as client:
                if attributes:
                    response = await client.publish(
                        TopicArn=topic_arn, MessageStructure="json", Message=msg, MessageAttributes=attributes
                    )
                else:
                    response = await client.publish(TopicArn=topic_arn, MessageStructure="json", Message=msg)

            _tracing.set_message_id(response)
            return response

    async def handle(self, message: Message, metadata: Metadata) -> bool:  # noqa: ARG002
        return bool(await self.publish(message))
