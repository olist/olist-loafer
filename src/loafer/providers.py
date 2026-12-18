from __future__ import annotations

import abc
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from .types import Message, SpanAttributes


class AbstractProvider(abc.ABC):
    @abc.abstractmethod
    async def fetch_messages(self) -> Iterable[Message]:
        """Return a sequence of messages to be processed.

        If no messages are available, this coroutine should return an empty list.
        """

    @abc.abstractmethod
    async def confirm_message(self, message: Message) -> None:
        """Confirm the message processing.

        After the message confirmation we should not receive the same message again.
        This usually means we need to delete the message in the provider.
        """

    async def message_not_processed(self, message: Message) -> None:  # noqa: B027
        """Perform actions when a message was not processed."""

    def trace_attributes(self, message: Message) -> SpanAttributes:  # noqa: ARG002
        """Return the OpenTelemetry attributes of the span that processes the message.

        They should follow the semantic conventions for messaging, with at least
        ``messaging.system.name`` and ``messaging.destination.name``.
        """
        return {}

    def trace_carrier(self, message: Message) -> Mapping[str, str]:  # noqa: ARG002
        """Return the headers of the message that carry its trace context.

        The span that processes the message is a child of the span they describe.
        """
        return {}

    def stop(self) -> None:  # noqa: B027
        """Stop the provider.

        If needed, the provider should perform clean-up actions.
        This method is called whenever we need to shutdown the provider.
        """
