"""HTTP/DB metrics and JSON logs; no request bodies or DSNs in logs."""
import contextvars
import json
import logging
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID, uuid4
from fastapi import Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

request_id = contextvars.ContextVar('request_id', default='')
HTTP_REQUESTS = Counter('nft_http_requests_total', 'Completed HTTP requests',
    ['service', 'method', 'route', 'status'])
HTTP_DURATION = Histogram('nft_http_request_duration_seconds', 'HTTP duration',
    ['service', 'method', 'route'], buckets=(.005,.01,.025,.05,.1,.25,.5,1,2,5))
DB_DURATION = Histogram('nft_db_operation_duration_seconds', 'Database operation duration',
    ['service', 'operation'], buckets=(.001,.005,.01,.025,.05,.1,.25,.5,1,2,5))
DB_ERRORS = Counter('nft_db_errors_total', 'Failed database operations', ['service','operation'])

class JsonFormatter(logging.Formatter):
    def format(self, record):
        data = {'timestamp': datetime.now(timezone.utc).isoformat(),
                'level': record.levelname.lower(), 'message': record.getMessage(),
                'request_id': request_id.get()}
        data.update(getattr(record, 'fields', {}))
        return json.dumps(data, ensure_ascii=False)

logger = logging.getLogger('nft-store')
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False

def log(service, message, level=logging.INFO, **fields):
    logger.log(level, message, extra={'fields': {'service': service, **fields}})

@contextmanager
def db_operation(service, operation):
    started = time.perf_counter()
    try:
        yield
    except Exception:
        DB_ERRORS.labels(service, operation).inc()
        raise
    finally:
        DB_DURATION.labels(service, operation).observe(time.perf_counter()-started)

class ObservabilityMiddleware:
    def __init__(self, app, service):
        self.app, self.service = app, service

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['path'] in ('/metrics', '/health'):
            return await self.app(scope, receive, send)
        headers = dict(scope.get('headers', []))
        try:
            rid = str(UUID(headers.get(b'x-request-id', b'').decode('ascii')))
        except (ValueError, UnicodeDecodeError):
            rid = str(uuid4())
        token = request_id.set(rid)
        started, status, error = time.perf_counter(), 500, None
        async def send_with_id(message):
            nonlocal status
            if message['type'] == 'http.response.start':
                status = message['status']
                message = {**message, 'headers': [
                    *message.get('headers', []), (b'x-request-id', rid.encode())]}
            await send(message)
        try:
            await self.app(scope, receive, send_with_id)
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            route = getattr(scope.get('route'), 'path', 'unmatched')
            method = scope.get('method','UNKNOWN')
            if method not in {'GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS'}:
                method = 'OTHER'
            elapsed = time.perf_counter()-started
            HTTP_REQUESTS.labels(self.service,method,route,str(status)).inc()
            HTTP_DURATION.labels(self.service,method,route).observe(elapsed)
            log(self.service, 'http_request',
                level=logging.ERROR if status >= 500 else logging.INFO,
                method=method, route=route, status=status,
                duration_ms=round(elapsed*1000,3), error_type=error)
            request_id.reset(token)

def instrument(app, service):
    app.add_middleware(ObservabilityMiddleware, service=service)
    @app.get('/metrics', include_in_schema=False)
    def metrics():
        return Response(generate_latest(), headers={'Content-Type': CONTENT_TYPE_LATEST})
