"""One real web server per role. Each call carries the same trace number."""
import logging, os, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from opentelemetry import propagate, trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter

role = os.environ["ROLE"]
resource = Resource.create({"service.name": role})
base = "http://otel-collector:4318/v1/"
spans = TracerProvider(resource=resource)
sender = OTLPSpanExporter(endpoint=base+"traces")
spans.add_span_processor(BatchSpanProcessor(sender))
tracer = spans.get_tracer("order")
numbers = OTLPMetricExporter(endpoint=base+"metrics")
reader = PeriodicExportingMetricReader(numbers, export_interval_millis=10000)
meters = MeterProvider(resource=resource, metric_readers=[reader])
count = meters.get_meter("order").create_counter("orders.received")
events = LoggerProvider(resource=resource)
logs = OTLPLogExporter(endpoint=base+"logs")
events.add_log_record_processor(BatchLogRecordProcessor(logs))
logger = logging.getLogger(role)
logger.setLevel(logging.INFO)
logger.addHandler(LoggingHandler(logger_provider=events))

routes = {"shop": ("orders", "orders:8000"), "orders": ("stock", "delay:9000")}

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parent = propagate.extract({k.lower():v for k,v in self.headers.items()})
        with tracer.start_as_current_span("receive "+role, context=parent,
                                          kind=trace.SpanKind.SERVER) as step:
            count.add(1)
            logger.info("Received order at %s", role)
            try:
                if role in routes:
                    name, address = routes[role]
                    with tracer.start_as_current_span("call "+name,
                                                      kind=trace.SpanKind.CLIENT):
                        headers = {}
                        propagate.inject(headers)
                        request = urllib.request.Request("http://"+address+"/order", headers=headers)
                        with urllib.request.urlopen(request, timeout=8) as response:
                            response.read()
                body = ("%032x" % step.get_span_context().trace_id).encode()
                self.send_response(200)
            except OSError as error:
                step.record_exception(error)
                step.set_status(trace.StatusCode.ERROR)
                self.send_response(502)
                body = b"Next service failed"
            self.end_headers()
            self.wfile.write(body)

ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
