import os, re, shutil, urllib.request, urllib.parse
BASE='https://newkwlab.com'
OUT='site'
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
seen=set()
def fetch(url):
    req=urllib.request.Request(url, headers={'User-Agent':'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(), r.geturl()
def save(path, data):
    dest=os.path.join(OUT, path.lstrip('/'))
    os.makedirs(os.path.dirname(dest) or OUT, exist_ok=True)
    open(dest,'wb').write(data)
    print('saved', path, len(data))
def page_path(url):
    p=urllib.parse.urlparse(url).path
    if p.endswith('/'): return p+'index.html'
    if '.' not in p.rsplit('/',1)[-1]: return p+'/index.html'
    return p
sitemap,_=fetch(BASE+'/sitemap.xml')
urls=re.findall(r'<loc>([^<]+)</loc>', sitemap.decode())
print('sitemap urls', len(urls))
assets=set()
for url in urls:
    try:
        data,final=fetch(url)
    except Exception as e:
        print('FAIL',url,e); continue
    save(page_path(url), data)
    text=data.decode(errors='ignore')
    for m in re.findall(r'(?:href|src)="([^"]+)"', text):
        u=urllib.parse.urljoin(BASE+'/', m)
        if u.startswith(BASE) and re.search(r'\.(css|js|png|jpg|jpeg|gif|svg|ico|webp|json|xml|txt|woff2?)(\?|$)', u):
            assets.add(u.split('?')[0])
for name in ['robots.txt','llms.txt','favicon.ico','404.html','_headers','_redirects']:
    assets.add(BASE+'/'+name)
for url in sorted(assets):
    p=urllib.parse.urlparse(url).path
    if p=='/sitemap.xml': continue
    try:
        data,_=fetch(url)
    except Exception as e:
        print('asset skip',url,e); continue
    save(p, data)
for slug in ['n8n','mcp','agent-skill','yt-intel-mcp']:
    data=open(f'pages/{slug}.html','rb').read()
    save(f'/{slug}/index.html', data)
sm=sitemap.decode()
for slug in ['n8n','mcp','agent-skill','yt-intel-mcp']:
    loc=f'{BASE}/{slug}/'
    if loc not in sm:
        sm=sm.replace('</urlset>', f'  <url><loc>{loc}</loc></url>\n</urlset>')
save('/sitemap.xml', sm.encode())
print('done')
