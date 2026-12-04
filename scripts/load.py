#!/usr/bin/env python3
"""Generate bounded demonstration traffic (default: 60 seconds)."""
import argparse,time,urllib.request,urllib.error
from uuid import uuid4
p=argparse.ArgumentParser()
p.add_argument('--seconds',type=int,default=60)
a=p.parse_args()
assert 1 <= a.seconds <= 600
end=time.monotonic()+a.seconds
while time.monotonic()<end:
    for url in ('http://localhost:8001/api/v1/users?limit=5',
                'http://localhost:8002/api/v1/nfts?limit=5',
                'http://localhost:8002/api/v1/nfts/'+str(uuid4())):
        try:
            with urllib.request.urlopen(url,timeout=5) as r:r.read()
        except urllib.error.HTTPError as e:
            if e.code!=404:raise
    time.sleep(.5)
print('Demo traffic complete')
