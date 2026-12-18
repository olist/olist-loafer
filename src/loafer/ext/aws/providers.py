from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, Unpack, overload

import botocore.exceptions

from loafer import _tracing
from loafer._compat import override
from loafer.exceptions import ProviderError
from loafer.providers import AbstractProvider

from .bases import BaseSQSClient, ClientOptions

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from types_aiobotocore_sqs import Client as SQSClient
    from types_aiobotocore_sqs.type_defs import (
        ReceiveMessageRequestQueueReceiveMessagesTypeDef,
        ReceiveMessageResultTypeDef,
    )

    from loafer.types import Message, SpanAttributes

logger = logging.getLogger(__name__)


def _string_values(attributes: object, key: str) -> dict[str, str]:
    if not isinstance(attributes, dict):
        return {}

    return {
        name: value[key]
        for name, value in attributes.items()
        if isinstance(value, dict) and isinstance(value.get(key), str)
    }


class SQSProvider(AbstractProvider, BaseSQSClient):
    @overload
    def __init__(
        self,
        queue_name: str,
        options: ReceiveMessageRequestQueueReceiveMessagesTypeDef | None = None,
        *,
        client: SQSClient,
    ) -> None: ...

    @overload
    def __init__(
        self,
        queue_name: str,
        options: ReceiveMessageRequestQueueReceiveMessagesTypeDef | None = None,
        **client_options: Unpack[ClientOptions],
    ) -> None: ...

    def __init__(
        self, queue_name: str, options: ReceiveMessageRequestQueueReceiveMessagesTypeDef | None = None, **kwargs: Any
    ):
        self.queue_name: str = queue_name
        self._options: ReceiveMessageRequestQueueReceiveMessagesTypeDef = options or {}
        super().__init__(**kwargs)

    def __str__(self) -> str:
        return f"<{type(self).__name__}: {self.queue_name}>"

    @override
    async def confirm_message(self, message: Message) -> None:
        receipt = message["ReceiptHandle"]
        logger.info("confirm message (ack/deletion), receipt=%r", receipt)

        queue_url = await self.get_queue_url(self.queue_name)
        async with self.get_client() as client:
            await client.delete_message(QueueUrl=queue_url, ReceiptHandle=receipt)

    @override
    async def fetch_messages(self) -> Iterable[Message]:
        logger.debug("fetching messages on %s", self.queue_name)
        queue_url: str = await self.get_queue_url(self.queue_name)
        async with self.get_client() as client:
            try:
                response: ReceiveMessageResultTypeDef = await client.receive_message(
                    QueueUrl=queue_url, **self._receive_options()
                )
            except (botocore.exceptions.BotoCoreError, botocore.exceptions.ClientError) as exc:
                msg = f"error fetching messages from queue={self.queue_name}: {exc!s}"
                raise ProviderError(msg) from exc

        return response.get("Messages", [])

    def _receive_options(self) -> ReceiveMessageRequestQueueReceiveMessagesTypeDef:
        """Return the options to receive messages, asking for the attributes that carry the trace context."""
        names = list(self._options.get("MessageAttributeNames", []))
        fields = [field for field in _tracing.propagation_fields() if field not in names]
        if not fields or "All" in names or ".*" in names:
            return self._options

        return {**self._options, "MessageAttributeNames": [*names, *fields]}

    @override
    def trace_attributes(self, message: Message) -> SpanAttributes:
        attributes = self._trace_attributes(self.queue_name)
        message_id = message.get("MessageId")
        if attributes and message_id:
            attributes[_tracing.MESSAGING_MESSAGE_ID] = message_id
        return attributes

    @override
    def trace_carrier(self, message: Message) -> Mapping[str, str]:
        carrier = _string_values(message.get("MessageAttributes"), "StringValue")
        body = message.get("Body")
        # SNS delivers its message attributes in the body, unless the subscription uses raw message delivery.
        if carrier or not isinstance(body, str) or '"MessageAttributes"' not in body:
            return carrier

        try:
            envelope = json.loads(body)
        except (ValueError, RecursionError):
            return carrier

        if isinstance(envelope, dict) and envelope.get("Type") == "Notification":
            return _string_values(envelope.get("MessageAttributes"), "Value")
        return carrier

    @override
    def stop(self) -> None:
        logger.info("stopping %s", self)
        return super().stop()
