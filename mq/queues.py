import argparse
import os
import pika

def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['exclusive', 'durable', 'auto'])
    p.add_argument('role', choices=['consume', 'send'])
    p.add_argument('--text', default='NFT created')
    a = p.parse_args()
    base = 'ikbo-63-23_savvin'
    url = os.getenv('AMQP_URL',
        'amqp://student:nft_lab@localhost:5672/%2F')
    with pika.BlockingConnection(pika.URLParameters(url)) as conn:
        ch = conn.channel()
        name = base + '_' + a.mode
        durable = a.mode == 'durable'
        if a.role == 'consume':
            ch.queue_declare(queue=name, durable=durable,
                exclusive=a.mode == 'exclusive',
                auto_delete=a.mode == 'auto')
            def callback(channel, method, props, body):
                print(body.decode(), flush=True)
                channel.basic_ack(method.delivery_tag)
            ch.basic_qos(prefetch_count=1)
            ch.basic_consume(queue=name, on_message_callback=callback)
            try:
                ch.start_consuming()
            except KeyboardInterrupt:
                ch.stop_consuming()
        else:
            if a.mode != 'exclusive':
                ch.queue_declare(queue=name, durable=durable,
                    auto_delete=a.mode == 'auto')
            ch.confirm_delivery()
            ch.basic_publish(exchange='', routing_key=name,
                body=a.text.encode(), mandatory=True,
                properties=pika.BasicProperties(
                    delivery_mode=2 if durable else 1))

if __name__ == '__main__':
    main()
