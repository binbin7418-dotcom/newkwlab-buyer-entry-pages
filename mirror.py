import os, re, shutil, sys, urllib.request, urllib.parse
# Sprint 011: never mirror the live domain (its own output; soft-404
# homepage copies poisoned old routes and sub-sitemaps). Mirror the last
# known-good immutable deployment d6655504 (2026-12-28T09:53Z) for hub
# routes, and sksktools.com (NewKwLab Tools) for /tools/* routes.
SOURCE = os.environ.get('MIRROR_SOURCE', 'https://d6655504.newkwlab-hub.pages.dev')
TOOLS = 'https://sksktools.com'
BASE = 'https://newkwlab.com'
OUT = 'site'
EXTRA_ROUTES = ['/buy/', '/report-watch/', '/report-watch/privacy.html', '/report-watch/terms.html', '/report-watch/support.html', '/page2md/docusaurus-to-markdown/', '/page2md/mintlify-to-markdown/', '/page2md/llms-txt-generator/', '/page2md/sitemap-to-markdown/', '/page2md/docs-to-markdown-for-cursor-claude/', '/page2md/firecrawl-alternative/', '/shopify-watch/white-label-report.html', '/email/bounce-cost-calculator/', '/email/fix-high-bounce-rate-instantly-smartlead/']
TOOL_ROUTES = {'/tools/': '/tools/', '/tools/json-formatter/': '/json-formatter/', '/tools/word-counter/': '/word-counter/', '/tools/password-generator/': '/password-generator/', '/tools/qr-code-generator/': '/qr-code-generator/'}
BUYER_SLUGS = ['n8n', 'mcp', 'agent-skill', 'yt-intel-mcp']
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(), r.geturl(), r.headers.get_content_type()

def save(path, data):
    dest = os.path.join(OUT, path.lstrip('/'))
    os.makedirs(os.path.dirname(dest) or OUT, exist_ok=True)
    with open(dest, 'wb') as f:
        f.write(data)
    print('saved', path, len(data))

def page_path(p):
    if p.endswith('/'):
        return p + 'index.html'
    if '.' not in p.rsplit('/', 1)[-1]:
        return p + '/index.html'
    return p

def is_html(data):
    return data.lstrip()[:15].lower().startswith((b'<!doctype html', b'<html'))

def valid(path, data):
    head = data.lstrip()[:200].lower()
    if path.endswith('.xml'):
        return head.startswith(b'<?xml') or b'<urlset' in head or b'<sitemapindex' in head
    if path.endswith(('.txt', '.json')) or path in ('/_headers', '/_redirects'):
        return not is_html(data)
    return True

sitemap, _, _ = fetch(SOURCE + '/sitemap.xml')
if not valid('/sitemap.xml', sitemap):
    sys.exit('source sitemap.xml is not XML')
paths = []
for loc in re.findall(r'<loc>([^<]+)</loc>', sitemap.decode()):
    p = urllib.parse.urlparse(loc).path or '/'
    if p not in paths:
        paths.append(p)
for p in EXTRA_ROUTES:
    if p not in paths:
        paths.append(p)
print('pages', len(paths), 'source', SOURCE)
assets = set()
homepage = None
missing = []; skipped = []
for p in paths:
    try:
        data, final, ctype = fetch(SOURCE + p)
    except Exception as e:
        print('FAIL', p, e)
        (missing if p in EXTRA_ROUTES else skipped).append(p)
        continue
    if p == '/':
        homepage = data
    elif b'Small software, built to be used daily' in data:
        print('SOFT404 homepage copy, refusing', p)
        (missing if p in EXTRA_ROUTES else skipped).append(p)
        continue
    save(page_path(p), data)
    text = data.decode(errors='ignore')
    for m in re.findall(r'(?:href|src)="([^"]+)"', text):
        u = urllib.parse.urljoin(SOURCE + p, m)
        if not u.startswith(SOURCE):
            continue
        ap = urllib.parse.urlparse(u).path
        if re.search(r'\.(css|js|png|jpg|jpeg|gif|svg|ico|webp|json|xml|txt|woff2?)$', ap):
            assets.add(ap)
for name in ['robots.txt', 'llms.txt', 'favicon.ico', '_headers', '_redirects']:
    assets.add('/' + name)
for ap in sorted(assets):
    if ap in ('/sitemap.xml', '/sitemap-tools.xml', '/sitemap-directory.xml'):
        continue
    try:
        data, final, ctype = fetch(SOURCE + ap)
    except Exception as e:
        print('asset skip', ap, e)
        continue
    if not valid(ap, data) or (homepage is not None and data == homepage):
        print('asset invalid/soft404, skipping', ap)
        continue
    save(ap, data)
for dest_path, src_path in TOOL_ROUTES.items():
    try:
        data, final, ctype = fetch(TOOLS + src_path)
    except Exception as e:
        print('FAIL tool', dest_path, e)
        missing.append(dest_path)
        continue
    if homepage is not None and data == homepage:
        missing.append(dest_path)
        continue
    save(page_path(dest_path), data)
save('/terms/index.html', b'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Terms of Service - NewKwLab</title></head><body><h1>Terms of Service</h1><p>NewKwLab provides independent tools, APIs and photo products. By using this site you agree to use the tools lawfully and at your own risk. Paid products are delivered as described on the <a href="/buy/">buy page</a>; contact support via that page for billing questions.</p><p><a href="/">NewKwLab home</a></p></body></html>'); save('/privacy/index.html', b'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Privacy Policy - NewKwLab</title></head><body><h1>Privacy Policy</h1><p>Most NewKwLab tools run in your browser and do not upload your input. We collect only the data needed to operate the site, process purchases and respond to support requests, and we do not sell personal data.</p><p><a href="/">NewKwLab home</a></p></body></html>'); 
for dest_path, src_path in {}.items():
    try:
        data, final, ctype = fetch(SOURCE + src_path)
        save(page_path(dest_path), data)
    except Exception as e:
        print('FAIL legal', dest_path, e)
        missing.append(dest_path)
save('/buy/success/index.html', b'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Thank you - NewKwLab</title></head><body><h1>Thank you for your purchase</h1><p>Your payment was received. Please check your email for your receipt and delivery details. If anything is missing, contact support via the <a href="/buy/">buy page</a>.</p><p><a href="/">NewKwLab home</a></p></body></html>\n')
for slug in BUYER_SLUGS:
    with open(f'pages/{slug}.html', 'rb') as f:
        save(f'/{slug}/index.html', f.read())
all_paths = [p for p in paths if p not in skipped] + list(TOOL_ROUTES) + ['/terms/', '/privacy/', '/buy/success/']
for slug in BUYER_SLUGS:
    if f'/{slug}/' not in all_paths:
        all_paths.append(f'/{slug}/')
def urlset(selected):
    rows = ''.join(f'  <url><loc>{BASE}{p}</loc></url>\n' for p in selected)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + rows + '</urlset>\n').encode()
save('/sitemap.xml', urlset(all_paths))
save('/sitemap-tools.xml', urlset([p for p in all_paths if p.startswith('/tools/')]))
save('/sitemap-directory.xml', urlset([p for p in all_paths if p.startswith(('/dir/', '/directory/'))])); save('/dir/sitemap.xml', urlset([p for p in all_paths if p.startswith('/dir/')])); save('/translate/sitemap.xml', urlset([p for p in all_paths if p.startswith('/translate/')]))
if not os.path.exists(os.path.join(OUT, 'llms.txt')):
    lines = ['# NewKwLab', '', '> Independent tools, APIs and photo products.', '']
    lines += [f'- {BASE}{p}' for p in all_paths]
    save('/llms.txt', ('\n'.join(lines) + '\n').encode())
save('/404.html', b'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Page not found - NewKwLab</title></head><body><h1>Page not found</h1><p><a href="/">NewKwLab home</a></p></body></html>\n')
if missing:
    sys.exit('missing required pages: ' + ', '.join(missing))
print('done')
