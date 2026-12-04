import json
from uuid import uuid4
import httpx
from fastapi.testclient import TestClient
from users.main import create_app
from nfts.main import check_owner
from observability import request_id, logger

class Repo:
    def init(self): pass
    def list(self, *args): return []
    def get(self, key): return None
    def put(self, data): return data

def test_request_id_route_labels_and_metrics():
    rid = str(uuid4())
    entity_id = str(uuid4())
    with TestClient(create_app(Repo())) as client:
        result = client.get('/api/v1/users/'+entity_id,
                            headers={'X-Request-ID': rid})
        assert result.status_code == 404
        assert result.headers['X-Request-ID'] == rid
        metrics = client.get('/metrics')
        assert metrics.status_code == 200
        assert 'route="/api/v1/users/{user_id}"' in metrics.text
        assert entity_id not in metrics.text
        assert 'status="404"' in metrics.text
        assert 'route="/metrics"' not in metrics.text
    assert request_id.get() == ''

def test_invalid_request_id_is_replaced():
    with TestClient(create_app(Repo())) as client:
        r = client.get('/api/v1/users',headers={'X-Request-ID':'arbitrary-data'})
        assert r.headers['X-Request-ID'] != 'arbitrary-data'
        from uuid import UUID
        UUID(r.headers['X-Request-ID'])

def test_outgoing_request_carries_id(monkeypatch):
    rid = str(uuid4())
    token = request_id.set(rid)
    observed = {}
    def fake_get(url, **kwargs):
        observed.update(kwargs)
        return httpx.Response(200)
    monkeypatch.setattr(httpx, 'get', fake_get)
    try:
        check_owner(uuid4())
    finally:
        request_id.reset(token)
    assert observed['headers']['X-Request-ID'] == rid
    assert observed['timeout'] == 2

def test_logs_do_not_contain_profile_payload():
    import io, logging
    from observability import JsonFormatter
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    try:
        with TestClient(create_app(Repo())) as client:
            client.post('/api/v1/users',json={
                'email':'private@example.org','display_name':'Private Name'})
    finally:
        logger.removeHandler(handler)
    line = stream.getvalue()
    assert 'private@example.org' not in line
    assert 'Private Name' not in line
    row = json.loads(line)
    assert row['service'] == 'users' and row['status'] == 201
