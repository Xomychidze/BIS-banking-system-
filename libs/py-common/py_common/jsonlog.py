import json, logging, os, time
from datetime import datetime, timezone
from py_common.correlation import get_correlation_id

SECRET_KEYS = ("password", "passwd", "token", "secret", "authorization", "api_key", "cookie")
_STD = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "correlation_id"}

def scrub(value):
    if isinstance(value, dict):
        return {k: "***" if any(s in str(k).lower() for s in SECRET_KEYS) else scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v) for v in value]
    return value

class CorrelationIdFilter(logging.Filter):
    def filter(self, record):
        record.correlation_id = get_correlation_id()
        a = record.args
        if isinstance(a, dict):
            record.args = scrub(a)
        elif isinstance(a, tuple):
            record.args = tuple(scrub(x) for x in a)
        return True

class JsonFormatter(logging.Formatter):
    def __init__(self, service="app"):
        super().__init__()
        self.service = service
    def format(self, record):
        ts = datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        body = {"ts": ts, "level": record.levelname, "service": self.service, "logger": record.name,
                "message": record.getMessage(), "correlation_id": getattr(record, "correlation_id", None)}
        extras = {k: v for k, v in record.__dict__.items() if k not in _STD and not k.startswith("_")}
        body.update(scrub(extras))
        if record.exc_info:
            body["exc"] = self.formatException(record.exc_info)
        return json.dumps(body, default=str)

class RequestLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.log = logging.getLogger("py_common.request")
    def __call__(self, request):
        t = time.perf_counter()
        response = self.get_response(request)
        ms = round((time.perf_counter() - t) * 1000, 1)
        s = response.status_code
        lvl = logging.ERROR if s >= 500 else logging.WARNING if s >= 400 else logging.INFO
        self.log.log(lvl, "request", extra={"method": request.method, "path": request.path, "status": s, "duration_ms": ms})
        return response

def build_logging_config(service, level=None):
    level = (level or os.environ.get("LOG_LEVEL", "INFO")).upper()
    return {"version": 1, "disable_existing_loggers": False,
            "filters": {"ctx": {"()": "py_common.jsonlog.CorrelationIdFilter"}},
            "formatters": {"json": {"()": "py_common.jsonlog.JsonFormatter", "service": service}},
            "handlers": {"stdout": {"class": "logging.StreamHandler", "stream": "ext://sys.stdout",
                                    "formatter": "json", "filters": ["ctx"]}},
            "root": {"handlers": ["stdout"], "level": level}}
