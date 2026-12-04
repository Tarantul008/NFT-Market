import os
from uuid import uuid4
import psycopg
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from common import Store
from users.main import create_app as users_app
from nfts.main import create_app as nfts_app

@pytest.fixture
def users_repo(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', os.environ['USERS_TEST_DSN'])
    return Store('users')

@pytest.fixture
def nfts_repo(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', os.environ['NFTS_TEST_DSN'])
    return Store('nfts')

def test_user_api(users_repo):
    with TestClient(users_app(users_repo)) as c:
        body = {'email': f'{uuid4()}@example.org',
                'display_name': 'Seller'}
        r = c.post('/api/v1/users', json=body)
        assert r.status_code == 201
        assert c.get(r.headers['Location']).json() == r.json()
        assert c.post('/api/v1/users', json=body).status_code == 409
        assert c.get(f'/api/v1/users/{uuid4()}').status_code == 404
        assert c.get('/api/v1/users/bad').status_code == 422
        assert c.get('/api/v1/users?limit=0').status_code == 422

def test_nft_api_and_outbox(nfts_repo):
    with TestClient(nfts_app(nfts_repo, checker=lambda _: None)) as c:
        body = {'owner_id': str(uuid4()), 'title': 'Art',
                'metadata_uri': 'https://example.org/nft.json'}
        r = c.post('/api/v1/nfts', json=body)
        assert r.status_code == 201
        assert c.get(r.headers['Location']).json() == r.json()
        with psycopg.connect(nfts_repo.dsn) as db:
            events = db.execute('SELECT body FROM outbox '
                "WHERE body->>'aggregate_id'=%s",
                (r.json()['id'],)).fetchall()
        assert len(events) == 1
        assert events[0][0]['event_type'] == 'nft.created'
        assert c.get(f'/api/v1/nfts/{uuid4()}').status_code == 404
        assert c.get('/api/v1/nfts/bad').status_code == 422
        body['title'] = ' '
        assert c.post('/api/v1/nfts', json=body).status_code == 422

def test_nft_dependency_unavailable(nfts_repo):
    def offline(_):
        raise HTTPException(503, 'users unavailable')
    with TestClient(nfts_app(nfts_repo, checker=offline)) as c:
        body = {'owner_id': str(uuid4()), 'title': 'Art',
                'metadata_uri': 'https://example.org/nft.json'}
        with psycopg.connect(nfts_repo.dsn) as db:
            before = db.execute('SELECT count(*) FROM nfts').fetchone()[0]
        assert c.post('/api/v1/nfts', json=body).status_code == 503
        with psycopg.connect(nfts_repo.dsn) as db:
            after = db.execute('SELECT count(*) FROM nfts').fetchone()[0]
        assert after == before
