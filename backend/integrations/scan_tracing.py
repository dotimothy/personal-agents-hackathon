"""Enable TraceRoot spans for scheduled scans only in provider-enabled launches."""
from contextlib import contextmanager
from dataclasses import dataclass
from time import monotonic
import logging
import os

_sdk = None


@dataclass
class Measurement:
    ms: int = 0
    traced: bool = False


def instrument(scan):
    global _sdk
    if os.getenv("RECOUP_PROVIDERS") != "1" or not os.getenv("TRACEROOT_API_KEY"):
        return scan
    try:
        import traceroot
        traceroot.initialize(integrations=[])
        wrapped = traceroot.observe(name="recoup.auto_scan", type="agent", tags=["auto-mode"],
                                    user_id="demo_user", capture_input=False, capture_output=False)(scan)
        _sdk = traceroot
        return wrapped
    except Exception:
        logging.getLogger(__name__).warning("TraceRoot unavailable. Using local scan events.")
        return scan


def current_id():
    return _sdk.get_current_trace_id() if _sdk else None


@contextmanager
def measure(name):
    """Measure exactly one invocation, including when the optional exporter is unavailable."""
    span = None
    reading = Measurement()
    if _sdk:
        try:
            from opentelemetry import trace
            span = trace.get_tracer("recoup.worker").start_span("recoup." + name)
            reading.traced = span.is_recording()
        except Exception:
            logging.getLogger(__name__).warning("Could not start optional provider span.")
    start = monotonic()
    try:
        yield reading
    finally:
        reading.ms = round((monotonic() - start) * 1000)
        if span:
            try:
                span.end()
            except Exception:
                logging.getLogger(__name__).warning("Could not finalize optional provider span.")
