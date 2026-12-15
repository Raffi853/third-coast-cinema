"""Read-only HTTPS, internal asset and outbound-link audit; no visitor tracking."""
import concurrent.futures
import json
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlparse

BASE = 'https://thethirdcoastcinema.com/'
class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.assets=set(); self.links=set(); self.ids=set(); self.anchors=set()
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if 'id' in a: self.ids.add(a['id'])
        if tag in ('img','script') and a.get('src'): self.assets.add(urljoin(BASE,a['src']))
        if tag=='a' and a.get('href'):
            if a['href'].startswith('#'): self.anchors.add(a['href'][1:])
            elif a['href'].startswith('https://'): self.links.add(a['href'])

def fetch(url):
    try:
        with urlopen(Request(url,headers={'User-Agent':'TCC-HealthCheck/1.0'}),timeout=25) as r:
            body=r.read()
            return {'url':url,'status':r.status,'final_url':r.url,'bytes':len(body)},body
    except Exception as e:
        return {'url':url,'error':str(e)},b''

def main():
    page,body=fetch(BASE); parser=Links(); parser.feed(body.decode('utf8',errors='replace'))
    required=parser.assets|{BASE,'https://www.thethirdcoastcinema.com/','http://thethirdcoastcinema.com/','http://www.thethirdcoastcinema.com/'}
    urls=required|parser.links
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results=list(pool.map(fetch,sorted(urls)))
    checks=[r for r,_ in results]
    failures=[r for r in checks if r['url'] in required and ('error' in r or not r.get('final_url','').startswith('https://'))]
    missing=sorted(parser.anchors-parser.ids)
    if missing: failures.append({'missing_anchors':missing})
    if b'Third Coast Cinema' not in body: failures.append({'homepage':'Expected brand missing'})
    report={'checked_at':datetime.now(timezone.utc).isoformat(),'page':page,'required_failures':failures,'external_checks':[r for r in checks if r['url'] not in required],'asset_checks':[r for r in checks if r['url'] in required], 'note':'HTTP success does not verify checkout or count visitors. External access errors require browser review.'}
    Path('health-report.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps(report,indent=2))
    return bool(failures)

if __name__=='__main__': sys.exit(main())
