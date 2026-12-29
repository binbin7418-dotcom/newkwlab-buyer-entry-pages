import os, re, shutil, struct, sys, urllib.request, urllib.parse
# Sprint 011: never mirror the live domain (its own output; soft-404
# homepage copies poisoned old routes and sub-sitemaps). Mirror the last
# known-good immutable deployment d6655504 (2026-12-28T09:53Z) for hub
# routes, and sksktools.com (NewKwLab Tools) for /tools/* routes.
# Sprint 013: /buy/success/ is a neutral, noindex status page (no payment
# backend exists, so it must never claim a payment was received), and the
# ReportWatch static assets are restored from the authorized originals in
# content-hub deliverables/report-watch/site/assets/ with validation.
SOURCE = os.environ.get('MIRROR_SOURCE', 'https://d6655504.newkwlab-hub.pages.dev')
TOOLS = 'https://sksktools.com'
BASE = 'https://newkwlab.com'
OUT = 'site'
RW_ASSETS = 'assets/report-watch'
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


def png_size(data):
    if len(data) < 24 or not data.startswith(b'\x89PNG\r\n\x1a\n') or data[12:16] != b'IHDR':
        return None
    return struct.unpack('>II', data[16:24])


def restore_report_watch_assets(missing):
    # Sprint 013: these 3 assets 404 on the mirrored deployment. Restore the
    # authorized originals; a missing/invalid asset fails the build instead
    # of silently shipping another 404 or an HTML soft-404 body.
    for name in ['main.css', 'icon-32.png', 'sheets-sidebar-1280x800.png']:
        dest = '/report-watch/assets/' + name
        try:
            data = open(os.path.join(RW_ASSETS, name), 'rb').read(); ctype = 'local'
            if name.endswith('.css'):
                if is_html(data) or b'{' not in data or len(data) < 100:
                    raise ValueError('not CSS (%d bytes, %s)' % (len(data), ctype))
                print('asset ok', dest, len(data), ctype)
            else:
                size = png_size(data)
                if not size or size[0] < 1 or size[1] < 1:
                    raise ValueError('not a PNG (%d bytes, %s)' % (len(data), ctype))
                if name == 'icon-32.png' and size != (32, 32):
                    raise ValueError('icon-32.png is %dx%d, expected 32x32' % size)
                print('asset ok', dest, len(data), ctype, '%dx%d' % size)
            save(dest, data)
        except Exception as e:
            print('FAIL asset', dest, e)
            missing.append(dest)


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
restore_report_watch_assets(missing)
# Sprint 013 BLOCKED: no owner-approved site-wide Terms/Privacy original was
# found (ReportWatch and Directory policies are product-specific and must not
# be copied to /terms/ or /privacy/). Keep the existing minimal pages until
# the owner supplies the formal site-wide text; do not expand them here.
save('/terms/index.html', b'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Terms of Service - NewKwLab</title></head><body><h1>Terms of Service</h1><p>NewKwLab provides independent tools, APIs and photo products. By using this site you agree to use the tools lawfully and at your own risk. Paid products are delivered as described on the <a href="/buy/">buy page</a>; contact support via that page for billing questions.</p><p><a href="/">NewKwLab home</a></p></body></html>'); save('/privacy/index.html', b'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Privacy Policy - NewKwLab</title></head><body><h1>Privacy Policy</h1><p>Most NewKwLab tools run in your browser and do not upload your input. We collect only the data needed to operate the site, process purchases and respond to support requests, and we do not sell personal data.</p><p><a href="/">NewKwLab home</a></p></body></html>');
for dest_path, src_path in {}.items():
    try:
        data, final, ctype = fetch(SOURCE + src_path)
        save(page_path(dest_path), data)
    except Exception as e:
        print('FAIL legal', dest_path, e)
        missing.append(dest_path)
# Sprint 013: neutral checkout-status page. No order/session is verified
# here, so it must not confirm a purchase; noindex and excluded from the
# sitemap and llms.txt below. Keep the /buy/success/ path unchanged.
save('/buy/success/index.html', b'<!doctype html>\n<html lang="en">\n<head>\n  <meta charset="utf-8">\n  <meta name="viewport" content="width=device-width, initial-scale=1">\n  <meta name="robots" content="noindex, nofollow">\n  <title>Checkout status | NewKwLab</title>\n  <meta name="description" content="Check the status of a NewKwLab checkout and find support if you need help with an order.">\n</head>\n<body>\n  <main>\n    <h1>Checkout status</h1>\n    <p>This page does not confirm that a payment or order was completed.</p>\n    <p>If you just completed checkout, please check your email for a receipt or delivery message from the payment provider. If you did not receive one, or if you reached this page directly, no order has been confirmed here.</p>\n    <p><a href="/buy/">Return to the buy page</a> or <a href="/report-watch/support.html">contact support</a> if you need help with an order.</p>\n  </main>\n</body>\n</html>\n')
for slug in BUYER_SLUGS:
    with open(f'pages/{slug}.html', 'rb') as f:
        save(f'/{slug}/index.html', f.read())
all_paths = [p for p in paths if p not in skipped and p != '/buy/success/'] + list(TOOL_ROUTES) + ['/terms/', '/privacy/']
for slug in BUYER_SLUGS:
    if f'/{slug}/' not in all_paths:
        all_paths.append(f'/{slug}/')
def urlset(selected):
    rows = ''.join(f'  <url><loc>{BASE}{p}</loc></url>\n' for p in selected)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + rows + '</urlset>\n').encode()
save('/sitemap.xml', urlset(all_paths))
save('/sitemap-tools.xml', urlset([p for p in all_paths if p.startswith('/tools/')]))
save('/sitemap-directory.xml', urlset([p for p in all_paths if p.startswith(('/dir/', '/directory/'))])); save('/dir/sitemap.xml', urlset([p for p in all_paths if p.startswith('/dir/')])); save('/translate/sitemap.xml', urlset([p for p in all_paths if p.startswith('/translate/')]))
llms_path = os.path.join(OUT, 'llms.txt')
if os.path.exists(llms_path):
    with open(llms_path, encoding='utf-8', errors='ignore') as f:
        llms_lines = [ln for ln in f.read().splitlines() if '/buy/success/' not in ln]
    save('/llms.txt', ('\n'.join(llms_lines) + '\n').encode())
else:
    lines = ['# NewKwLab', '', '> Independent tools, APIs and photo products.', '']
    lines += [f'- {BASE}{p}' for p in all_paths]
    save('/llms.txt', ('\n'.join(lines) + '\n').encode())
save('/404.html', b'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Page not found - NewKwLab</title></head><body><h1>Page not found</h1><p><a href="/">NewKwLab home</a></p></body></html>\n')
if missing:
    sys.exit('missing required pages: ' + ', '.join(missing))
print('done')

# 016: restore deep pages listed only in sub-sitemaps (dir/tests, translate/image-translator)
import re as _re
for _sub in ('/dir/sitemap.xml', '/translate/sitemap.xml'):
    try:
        _data, _f, _c = fetch(SOURCE + _sub)
        _locs = _re.findall(rb'<loc>([^<]+)</loc>', _data)
    except Exception as e:
        print('FAIL sub-sitemap', _sub, e)
        continue
    for _loc in _locs:
        _p = urllib.parse.urlparse(_loc.decode()).path
        if _p in paths or _p in all_paths:
            continue
        try:
            _d, _f, _c = fetch(SOURCE + _p)
        except Exception as e:
            print('FAIL deep', _p, e)
            missing.append(_p)
            continue
        if homepage is not None and _d == homepage:
            missing.append(_p)
            continue
        save(page_path(_p), _d)
        paths.append(_p)
        all_paths.append(_p)
        print('deep restored', _p)
# 016-C1: EmailCheck pages from emd repo (source deployment is stale)
_EMD = 'https://raw.githubusercontent.com/binbin7418-dotcom/emd-emailcheck-site/main/'
for _p in list(all_paths):
    if not _p.startswith('/email/'):
        continue
    _rel = _p[len('/email/'):]
    _rel = (_rel + 'index.html') if (_rel == '' or _rel.endswith('/')) else _rel
    try:
        _d, _f, _c = fetch(_EMD + _rel)
    except Exception as e:
        print('email override skip', _p, e)
        continue
    save(page_path(_p), _d)
    print('email override', _p)
try:
    _d, _f, _c = fetch(_EMD + 'assets/app.js')
    save('/email/assets/app.js', _d)
except Exception as e:
    print('email asset skip', e)
save('/sitemap.xml', urlset(all_paths))
save('/dir/sitemap.xml', urlset([p for p in all_paths if p.startswith('/dir/')]))
save('/translate/sitemap.xml', urlset([p for p in all_paths if p.startswith('/translate/')]))
print('016 counts dir/translate', len([p for p in all_paths if p.startswith('/dir/')]), len([p for p in all_paths if p.startswith('/translate/')]))
if missing:
    sys.exit('missing required pages: ' + ', '.join(missing))
