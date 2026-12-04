import json
import os
import time
import pika
import psycopg
from common import Store
from observability import log

def main():
    Store('nfts').init()
    while True:
        try:
            params = pika.URLParameters(os.environ['AMQP_URL'])
            with pika.BlockingConnection(params) as conn:
                ch = conn.channel()
                ch.exchange_declare(exchange='nft.events',
                    exchange_type='topic', durable=True)
                ch.queue_declare(queue='catalog.nft-created',
                    durable=True)
                ch.queue_bind(queue='catalog.nft-created',
                    exchange='nft.events', routing_key='nft.created')
                ch.confirm_delivery()
                while True:
                    with psycopg.connect(os.environ['DATABASE_URL']) as db:
                        rows = db.execute('SELECT id, body FROM outbox '
                            'WHERE sent = false ORDER BY id LIMIT 20 '
                            'FOR UPDATE SKIP LOCKED').fetchall()
                        for event_id, body in rows:
                            ch.basic_publish(exchange='nft.events',
                                routing_key='nft.created',
                                body=json.dumps(body).encode(),
                                mandatory=True,
                                properties=pika.BasicProperties(
                                    delivery_mode=2,
                                    content_type='application/json',
                                    message_id=str(event_id)))
                            log('publisher', 'event_published', event_id=str(event_id))
                            db.execute('UPDATE outbox SET sent=true '
                                'WHERE id=%s', (event_id,))
                    # Service I/O keeps AMQP heartbeats alive.
                    conn.sleep(1)
        except (pika.exceptions.AMQPError, psycopg.Error) as e:
            log('publisher', 'publish_retry', error_type=type(e).__name__)
            time.sleep(2)

if __name__ == '__main__':
    main()
