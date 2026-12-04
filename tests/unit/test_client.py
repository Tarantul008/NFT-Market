from uuid import uuid4
import httpx
import pytest
from fastapi import HTTPException
from nfts.main import check_owner

@pytest.mark.parametrize('code,expected', [(404, 422), (500, 503)])
def test_owner_http_errors(monkeypatch, code, expected):
    def fake_get(*args, **kwargs):
        return httpx.Response(code)
    monkeypatch.setattr(httpx, 'get', fake_get)
    with pytest.raises(HTTPException) as exc:
        check_owner(uuid4())
    assert exc.value.status_code == expected

def test_owner_timeout(monkeypatch):
    def fake_get(*args, **kwargs):
        raise httpx.ConnectTimeout('offline')
    monkeypatch.setattr(httpx, 'get', fake_get)
    with pytest.raises(HTTPException) as exc:
        check_owner(uuid4())
    assert exc.value.status_code == 503
