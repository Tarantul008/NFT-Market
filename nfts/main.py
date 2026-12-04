import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import UUID, uuid4
import httpx
from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, Field, HttpUrl, field_validator
from common import Store
from observability import instrument, request_id

class NftIn(BaseModel):
    owner_id: UUID
    title: str = Field(min_length=1, max_length=120)
    metadata_uri: HttpUrl

    @field_validator('title')
    @classmethod
    def nonblank_title(cls, v):
        if not v.strip():
            raise ValueError('blank title')
        return v.strip()

def check_owner(owner_id):
    base = os.getenv('USERS_URL', 'http://users:8000')
    try:
        r = httpx.get(f'{base}/api/v1/users/{owner_id}', timeout=2,
            headers={'X-Request-ID': request_id.get()})
    except httpx.RequestError:
        raise HTTPException(503, 'users unavailable')
    if r.status_code == 404:
        raise HTTPException(422, 'owner does not exist')
    if r.status_code != 200:
        raise HTTPException(503, 'users unavailable')

def register_nft(repo, checker, body):
    checker(body.owner_id)
    data = dict(body.model_dump(mode='json'), id=str(uuid4()),
        status='CREATED',
        created_at=datetime.now(timezone.utc).isoformat())
    return repo.put(data)

def create_app(repo=None, checker=check_owner):
    @asynccontextmanager
    async def lifespan(app):
        app.state.repo = repo if repo is not None else Store('nfts')
        app.state.repo.init()
        yield

    app = FastAPI(title='NftService', lifespan=lifespan)

    @app.get('/health')
    def health():
        app.state.repo.list(1, 0)
        return {'status': 'ok'}

    @app.post('/api/v1/nfts', status_code=201)
    def create(body: NftIn, response: Response):
        result = register_nft(app.state.repo, checker, body)
        response.headers['Location'] = '/api/v1/nfts/' + result['id']
        return result

    @app.get('/api/v1/nfts/{nft_id}')
    def get(nft_id: UUID):
        data = app.state.repo.get(str(nft_id))
        if data is None:
            raise HTTPException(404, 'nft not found')
        return data
    @app.get('/api/v1/nfts')
    def listing(limit: int = Query(20, ge=1, le=100),
                offset: int = Query(0, ge=0)):
        return {'items': app.state.repo.list(limit, offset)}

    instrument(app, "nfts")
    return app

app = create_app()
