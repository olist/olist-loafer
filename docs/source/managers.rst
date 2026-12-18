Running
-------

Run the ``LoaferDispatcher`` (at ``loafer.dispatchers``) with ``asyncio.run``,
sharing one aiobotocore SQS client between all the :doc:`routes`::

    import asyncio
    import contextlib
    import signal

    from aiobotocore.config import AioConfig
    from aiobotocore.session import get_session
    from loafer.dispatchers import LoaferDispatcher
    from loafer.ext.aws.routes import SQSRoute

    from .handlers import handle_order, handle_refund


    async def main():
        # Stop on SIGTERM, as on SIGINT (Ctrl+C)
        loop = asyncio.get_running_loop()
        task = asyncio.current_task()
        assert task is not None
        signal.signal(signal.SIGTERM, lambda *_: loop.call_soon_threadsafe(task.cancel))

        workers = 10
        # One connection per route (2 here) and one per worker
        config = AioConfig(max_pool_connections=2 + workers)
        async with get_session().create_client("sqs", config=config) as sqs_client:
            routes = [
                SQSRoute(
                    "orders-queue",
                    {"client": sqs_client, "options": {"WaitTimeSeconds": 20}},
                    handler=handle_order,
                ),
                SQSRoute(
                    "refunds-queue",
                    {"client": sqs_client, "options": {"WaitTimeSeconds": 20}},
                    handler=handle_refund,
                ),
            ]
            dispatcher = LoaferDispatcher(routes, workers=workers, queue_size=100)
            try:
                await dispatcher.dispatch_providers()
            finally:
                dispatcher.stop()


    if __name__ == "__main__":
        # A stop by a signal is not an error
        with contextlib.suppress(asyncio.CancelledError, KeyboardInterrupt):
            asyncio.run(main())

Without a ``client``, every route creates and closes a new SQS client for each
request it makes, such as each ``ReceiveMessage`` and ``DeleteMessage``. A
shared client keeps one connection pool and one configuration for the whole
service. Loafer never closes a client it was given: the ``async with`` block
does. ``SQSHandler`` and ``SNSHandler`` take a ``client`` keyword argument as
well.

Size the shared client's connection pool with
``AioConfig(max_pool_connections=...)``: at least the number of routes plus
``workers``. Each route holds a connection for as long as a ``ReceiveMessage``
long poll lasts (up to 20 seconds with ``WaitTimeSeconds=20``), and each worker
needs one to delete its message. The default pool has 10 connections; once
routes and workers need more, requests wait for a free connection, and
deletes and fetches can stall behind the long polls. A handler that uses the
same client runs in its worker, before the delete, so it needs no extra
connection unless it makes concurrent requests.

``dispatch_providers()`` runs until it is cancelled. Cancelling it cancels the
messages being processed, which are left in the queue. ``dispatcher.stop()``
calls the ``stop()`` method of the providers and of the class-based handlers.

``LoaferDispatcher`` takes:

    * ``workers`` (default: the number of routes, at least 5): how many
      messages are processed concurrently.
    * ``queue_size`` (default: 10 per route): how many messages are fetched but
      not processed yet.
    * ``worker_timeout`` (optional): cancels the processing of a message after
      that many seconds, leaving it in the queue.

To fetch one batch from each route, process it and return, for scripts and
tests, call ``await dispatcher.dispatch_providers(forever=False)``.


LoaferManager
~~~~~~~~~~~~~

.. deprecated:: 8.0.0

    ``LoaferManager`` (at ``loafer.managers``) and ``LoaferRunner`` (at
    ``loafer.runners``) are deprecated and will be removed in the next major
    release. Run the dispatcher as shown above instead.
