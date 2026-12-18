from __future__ import annotations

from typing import TYPE_CHECKING

import sentry_sdk

if TYPE_CHECKING:
    from loafer.types import ErrorHandler, ExcInfo, Message


def sentry_handler(*, delete_message: bool = False) -> ErrorHandler:
    async def send_to_sentry(exc_info: ExcInfo, message: Message) -> bool:
        scope: sentry_sdk.Scope = sentry_sdk.get_current_scope()
        scope.set_extra("message", message)
        sentry_sdk.capture_exception(exc_info)
        return delete_message

    return send_to_sentry
