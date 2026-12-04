import os
from uuid import uuid4
from observability import db_operation
import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

class Store:
    def __init__(self, kind):
        assert kind in {'users', 'nfts'}
        self.kind = kind
        self.table = sql.Identifier(kind)
        self.dsn = os.environ['DATABASE_URL']

    def init(self):
        with db_operation(self.kind, "init"), psycopg.connect(
                self.dsn, connect_timeout=5) as c:
            c.execute(sql.SQL('CREATE TABLE IF NOT EXISTS {} '
                '(id uuid PRIMARY KEY, data jsonb NOT NULL)')
                .format(self.table))
            if self.kind == 'users':
                c.execute("CREATE UNIQUE INDEX IF NOT EXISTS "
                    "users_email ON users ((data->>'email'))")
            else:
                c.execute('CREATE TABLE IF NOT EXISTS outbox ('
                    'id uuid PRIMARY KEY, body jsonb NOT NULL, '
                    'sent boolean NOT NULL DEFAULT false)')

    def put(self, data):
        # Record and event commit or roll back together.
        with db_operation(self.kind, "put"), psycopg.connect(
                self.dsn, connect_timeout=5) as c:
            c.execute(sql.SQL('INSERT INTO {} VALUES (%s, %s)')
                .format(self.table), (data['id'], Jsonb(data)))
            if self.kind == 'nfts':
                event = {
                    'event_id': str(uuid4()),
                    'event_type': 'nft.created', 'version': 1,
                    'aggregate_id': data['id'],
                    'occurred_at': data['created_at'],
                    'data': data,
                }
                c.execute('INSERT INTO outbox (id, body) '
                    'VALUES (%s, %s)',
                    (event['event_id'], Jsonb(event)))
        return data

    def get(self, key):
        with db_operation(self.kind, "get"), psycopg.connect(
                self.dsn, connect_timeout=5) as c:
            row = c.execute(sql.SQL('SELECT data FROM {} '
                'WHERE id = %s').format(self.table), (key,)).fetchone()
        return row[0] if row else None

    def list(self, limit=20, offset=0):
        with db_operation(self.kind, "list"), psycopg.connect(
                self.dsn, connect_timeout=5) as c:
            rows = c.execute(sql.SQL('SELECT data FROM {} '
                'ORDER BY id LIMIT %s OFFSET %s').format(self.table),
                (limit, offset)).fetchall()
        return [r[0] for r in rows]
