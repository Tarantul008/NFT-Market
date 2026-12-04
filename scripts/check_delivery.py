#!/usr/bin/env python3
"""Read exact outbox record and RabbitMQ queue without consuming messages."""
import argparse,json,subprocess,time
from pathlib import Path
from smoke import http

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--project',default='micr')
    p.add_argument('--smoke',default='evidence/smoke.json')
    p.add_argument('--output',default='evidence/delivery.json')
    a=p.parse_args()
    nft_id=json.loads(Path(a.smoke).read_text())['nft_id']
    from uuid import UUID
    UUID(nft_id)
    # UUID validated before embedding it in this local diagnostic SQL.
    sql="SELECT sent FROM outbox WHERE body->>'aggregate_id'='"+nft_id+"'"
    sent=False
    for _ in range(60):
        r=subprocess.run(['docker','compose','-p',a.project,'exec','-T','nfts-db',
            'psql','-U','nfts','-d','nfts','-tAc',sql],check=True,capture_output=True,text=True)
        if r.stdout.strip()=='t':
            sent=True
            break
        time.sleep(2)
    assert sent,'Event not confirmed by publisher'
    import base64
    auth=base64.b64encode(b'student:nft_lab').decode()
    queue=http('http://localhost:15672/api/queues/%2F/catalog.nft-created',
               headers={'Authorization':'Basic '+auth})[0]
    assert queue['durable'] is True
    result={'nft_id':nft_id,'outbox_sent':True,'queue_durable':True,
            'queue_messages':queue.get('messages',0)}
    Path(a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
