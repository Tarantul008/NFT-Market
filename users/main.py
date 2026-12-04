from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import UUID, uuid4
import psycopg
from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator
from common import Store
from observability import instrument, request_id

class UserIn(BaseModel):
    email: str = Field(max_length=254,
        pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
    display_name: str = Field(min_length=1, max_length=80)

    @field_validator('email', mode='before')
    @classmethod
    def normalize_email(cls, v):
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator('display_name')
    @classmethod
    def nonblank_name(cls, v):
        if not v.strip():
            raise ValueError('blank name')
        return v.strip()

def create_app(repo=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.repo = repo if repo is not None else Store('users')
        app.state.repo.init()
        yield

    app = FastAPI(title='UserService', lifespan=lifespan)

    @app.get('/health')
    def health():
        app.state.repo.list(1, 0)
        return {'status': 'ok'}

    @app.post('/api/v1/users', status_code=201)
    def create(body: UserIn, response: Response):
        data = dict(body.model_dump(), id=str(uuid4()),
             created_at=datetime.now(timezone.utc).isoformat())
        try:
             result = app.state.repo.put(data)
        except psycopg.errors.UniqueViolation:
             raise HTTPException(409, 'email already exists')
        response.headers['Location'] = '/api/v1/users/' + data['id']
        return result

    @app.get('/api/v1/users/{user_id}')
    def get(user_id: UUID):
        data = app.state.repo.get(str(user_id))
        if data is None:
            raise HTTPException(404, 'user not found')
        return data

    @app.get('/api/v1/users')
    def listing(limit: int = Query(20, ge=1, le=100),
                offset: int = Query(0, ge=0)):
        return {'items': app.state.repo.list(limit, offset)}

    instrument(app, "users")
    return app

app = create_app()
