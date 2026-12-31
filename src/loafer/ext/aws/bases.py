from __future__ import annotations

__lazy_modules__ = ["aiobotocore.session"]

from contextlib import AbstractAsyncContextManager, nullcontext
from typing import TYPE_CHECKING, Any, Generic, Literal, TypedDict, TypeVar, Unpack, cast, overload

from aiobotocore.session import get_session

from loafer import _tracing

if TYPE_CHECKING:
    from aiobotocore.session import AioSession
    from types_aiobotocore_sns import Client as SNSClient
    from types_aiobotocore_sqs import Client as SQSClient
    from types_aiobotocore_sqs.type_defs import GetQueueUrlResultTypeDef

ClientT = TypeVar("ClientT", "SNSClient", "SQSClient")

DEFAULT_SESSION = None


def _setup_default_session() -> None:
    global DEFAULT_SESSION  # noqa: PLW0603
    DEFAULT_SESSION = get_session()


def get_default_session() -> AioSession:
    if not DEFAULT_SESSION:
        _setup_default_session()

    assert DEFAULT_SESSION  # noqa: S101
    return DEFAULT_SESSION


class ClientOptions(TypedDict, total=False):
    api_version: str | None
    aws_access_key_id: str | None
    aws_secret_access_key: str | None
    aws_session_token: str | None
    endpoint_url: str | None
    region_name: str | None
    use_ssl: bool
    verify: str | bool | None


class _BotoClient(Generic[ClientT]):
    boto_service_name: Literal["sns", "sqs"]

    # Pyrefly does not match the constrained ClientT of this overload against the implementation.
    @overload
    def __init__(self, *, client: ClientT) -> None: ...  # pyrefly: ignore[inconsistent-overload]

    @overload
    def __init__(self, **client_options: Unpack[ClientOptions]) -> None: ...

    def __init__(self, *, client: ClientT | None = None, **client_options: Unpack[ClientOptions]) -> None:
        self._client: ClientT | None = client or None
        self._client_options: ClientOptions = {}
        if not client:
            self._client_options = {
                "api_version": client_options.get("api_version"),
                "aws_access_key_id": client_options.get("aws_access_key_id"),
                "aws_secret_access_key": client_options.get("aws_secret_access_key"),
                "aws_session_token": client_options.get("aws_session_token"),
                "endpoint_url": client_options.get("endpoint_url"),
                "region_name": client_options.get("region_name"),
                "use_ssl": client_options.get("use_ssl", True),
                "verify": client_options.get("verify"),
            }

    def get_client(self) -> AbstractAsyncContextManager[ClientT, None]:
        if self._client is not None:
            return nullcontext(self._client)

        return cast(
            "AbstractAsyncContextManager[ClientT, None]",
            get_default_session().create_client(self.boto_service_name, **self._client_options),
        )


class BaseSQSClient(_BotoClient["SQSClient"]):
    boto_service_name = "sqs"

    @overload
    def __init__(self, *, client: SQSClient) -> None: ...

    @overload
    def __init__(self, **client_options: Unpack[ClientOptions]) -> None: ...

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self._cached_queue_urls: dict[str, str] = {}

    async def get_queue_url(self, queue: str) -> str:
        if queue and (queue.startswith(("http://", "https://"))):
            name = queue.rsplit("/", maxsplit=1)[-1]
            self._cached_queue_urls[name] = queue
            queue = name

        if queue not in self._cached_queue_urls:
            async with self.get_client() as client:
                response: GetQueueUrlResultTypeDef = await client.get_queue_url(QueueName=queue)
                self._cached_queue_urls[queue] = response["QueueUrl"]

        return self._cached_queue_urls[queue]

    def _trace_attributes(self, queue: str) -> dict[str, str]:
        if not _tracing.ENABLED:
            return {}

        name = queue.rsplit("/", maxsplit=1)[-1] if queue.startswith(("http://", "https://")) else queue
        attributes = {
            _tracing.MESSAGING_SYSTEM_NAME: _tracing.MessagingSystemNameValues.AWS_SQS.value,
            _tracing.MESSAGING_DESTINATION_NAME: name,
        }
        queue_url = queue if queue != name else self._cached_queue_urls.get(name)
        if queue_url:
            attributes[_tracing.AWS_SQS_QUEUE_URL] = queue_url
        return attributes


class BaseSNSClient(_BotoClient["SNSClient"]):
    boto_service_name = "sns"

    async def get_topic_arn(self, topic: str) -> str:
        # A topic name has no colons, and the partition is not always "aws", e.g. "arn:aws-cn:sns:..."
        if topic.startswith("arn:"):
            return topic
        return f"arn:aws:sns:*:{topic}"

    def _trace_attributes(self, topic_arn: str) -> dict[str, str]:
        if not _tracing.ENABLED:
            return {}

        return {
            _tracing.MESSAGING_SYSTEM_NAME: _tracing.MessagingSystemNameValues.AWS_SNS.value,
            _tracing.MESSAGING_DESTINATION_NAME: topic_arn.rsplit(":", maxsplit=1)[-1],
            _tracing.AWS_SNS_TOPIC_ARN: topic_arn,
        }
