Tutorial
--------

For this tutorial we assume you already have ``loafer`` installed and your
aws credentials configured.

Let's create a repository named ``foobar`` with the following structure::

    foobar/
        handlers.py
        routes.py
        __main__.py
        __init__.py  # empty file


The ``handlers.py``::

    import asyncio

    async def print_handler(message, *args):
        print('message is {}'.format(message))
        print('args is {}'.format(args))

        # mimic IO processing
        await asyncio.sleep(0.1)
        return True


    async def error_handler(exc_type, exc, message):
        print('exception {} received'.format(exc_type))
        # do not delete the message that originated the error
        return  False


The ``routes.py``::

    from loafer.ext.aws.routes import SQSRoute
    from .handlers import print_handler, error_handler


    # assuming a queue named "loafer-test"
    def create_routes(sqs_client):
        return [
            SQSRoute('loafer-test', {'client': sqs_client, 'options': {'WaitTimeSeconds': 3}},
                     handler=print_handler,
                     error_handler=error_handler),
        ]


The ``__main__.py``::

    import asyncio

    from aiobotocore.session import get_session
    from loafer.dispatchers import LoaferDispatcher
    from .routes import create_routes


    async def main():
        # one SQS client, shared by every route
        async with get_session().create_client('sqs') as sqs_client:
            dispatcher = LoaferDispatcher(create_routes(sqs_client))
            try:
                await dispatcher.dispatch_providers()
            finally:
                dispatcher.stop()


    asyncio.run(main())

See :doc:`managers` for how to stop on ``SIGTERM`` and tune the dispatcher.


To execute::

    $ python -m foobar


To see any output, publish some messages using AWS dashboard or utilities like `awscli`_.

For example::

    $ aws sqs send-message --queue-url http://<url-part>/loafer-test --message-body '{"key": true}'

.. _awscli: https://github.com/aws/aws-cli
