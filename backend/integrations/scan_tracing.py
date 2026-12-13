"""Enable TraceRoot spans for scheduled scans only in provider-enabled launches."""
import logging
import os

_sdk = None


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
