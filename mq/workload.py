import argparse
import os
import time
import pika

CONFIG = {'fanout': ('#', True),
          'direct': ('*', False), 'topic': ('-', True)}

def topology(ch, kind, group):
    durable = CONFIG[kind][1]
    exchange = 'ikbo63.nft.' + kind
    queue = 'ikbo-63-23_savvin_' + kind + '_' + group
    ch.exchange_declare(exchange=exchange,
        exchange_type=kind, durable=durable)
    ch.queue_declare(queue=queue, durable=durable)
    key = {'fanout': '', 'direct': group,
           'topic': group + '.#'}[kind]
    ch.queue_bind(exchange=exchange, queue=queue, routing_key=key)
    return exchange, queue

def main():
    p = argparse.ArgumentParser()
    p.add_argument('kind', choices=CONFIG)
    p.add_argument('role', choices=['consume', 'send'])
    p.add_argument('group', choices=['catalog', 'audit'])
    p.add_argument('--text', default='NFT')
    a = p.parse_args()
    symbol, durable = CONFIG[a.kind]
    url = os.getenv('AMQP_URL',
        'amqp://student:nft_lab@localhost:5672/%2F')
    with pika.BlockingConnection(pika.URLParameters(url)) as conn:
        ch = conn.channel()
        # Both subscriptions exist even before consumers start.
        for group in ['catalog', 'audit']:
            topology(ch, a.kind, group)
        exchange, queue = topology(ch, a.kind, a.group)
        if a.role == 'send':
            key = a.group + '.nft.created' if a.kind == 'topic' else a.group
            ch.confirm_delivery()
            ch.basic_publish(exchange=exchange, routing_key=key,
                body=a.text.encode(), mandatory=True,
                properties=pika.BasicProperties(
                    delivery_mode=2 if durable else 1))
            return
        def callback(channel, method, props, body):
            text = body.decode()
            # Avoid blocking the AMQP heartbeat during the simulated load.
            conn.sleep(text.count(symbol))
            print(queue, text, flush=True)
            channel.basic_ack(method.delivery_tag)
        ch.basic_qos(prefetch_count=1)
        ch.basic_consume(queue=queue, on_message_callback=callback)
        try:
             ch.start_consuming()
        except KeyboardInterrupt:
             ch.stop_consuming()

if __name__ == '__main__':
    main()
