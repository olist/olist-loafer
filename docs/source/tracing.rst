Tracing
-------

Loafer traces messages with `OpenTelemetry`_ when the ``opentelemetry`` extra is
installed::

    $ pip install olist-loafer[opentelemetry]

Tracing is enabled whenever ``opentelemetry-api`` and
``opentelemetry-semantic-conventions`` can be imported, in the releases the extra
requires or newer, even when something else installed them. With older releases,
tracing stays disabled.

The extra does not install the OpenTelemetry SDK. Spans are recorded and exported once
the application configures the OpenTelemetry SDK, as for any other instrumented
library; without it, tracing does nothing.

Span names and attributes follow the `semantic conventions for messaging`_, which are
not stable yet and may change between releases.


Processing
~~~~~~~~~~

Every message is processed in its own span, which covers the handler, the error
handler and the acknowledgement of the message:

    * name: ``process <queue>``, kind ``CONSUMER``
    * ``messaging.operation.name`` and ``messaging.operation.type``: ``process``
    * ``messaging.system.name``: ``aws.sqs``
    * ``messaging.destination.name``: the queue name
    * ``messaging.message.id``: the SQS ``MessageId``
    * ``aws.sqs.queue.url``: the queue URL
    * ``error.type``: the exception class, when the handler raises or is cancelled
      (as by ``worker_timeout``). The span also records the exception and has the
      ``ERROR`` status. ``DeleteMessage`` and a handler returning ``False`` are not
      errors.

The span is current while the handler runs, so the spans and logs of the handler
belong to it.

When the message carries a trace context, the span is a child of the span that
published the message, to which it also has a link, so one trace follows the message
from its publisher. Otherwise the span starts a new trace.

``SQSProvider`` reads the trace context from the SQS message attributes or, for
messages delivered by SNS without raw message delivery, from the message attributes
in the SNS envelope. It asks SQS for those attributes by adding their names
(``traceparent``, ``tracestate`` and ``baggage`` with the default propagators) to the
``MessageAttributeNames`` option.

The publisher must send the trace context in the message attributes, as the
handlers below do. The OpenTelemetry instrumentation of botocore, which also covers
aiobotocore, only does it when publishing to SNS, and the instrumentation of
``boto3sqs`` when sending to SQS with boto3. Any other publisher must inject the
context itself.


Publishing
~~~~~~~~~~

``SQSHandler`` and ``SNSHandler`` publish in a span of kind ``PRODUCER``, named
``send <queue>`` or ``publish <topic>``, and send its trace context in the message
attributes.

SQS and SNS count the message attributes in the size of the message, so a message
close to the maximum size, or published with a large baggage, may no longer fit.


Custom providers
~~~~~~~~~~~~~~~~

A custom provider describes its messages by overriding two optional methods:

.. code:: python

    class MyProvider(AbstractProvider):
        def trace_attributes(self, message):
            return {
                "messaging.system.name": "my-broker",
                "messaging.destination.name": "my-queue",
                "messaging.message.id": message["id"],
            }

        def trace_carrier(self, message):
            # The headers that carry the trace context, such as ``traceparent``
            return message["headers"]

Without ``messaging.destination.name``, the span is named after the route.

.. _OpenTelemetry: https://opentelemetry.io/
.. _semantic conventions for messaging: https://opentelemetry.io/docs/specs/semconv/messaging/messaging-spans/
