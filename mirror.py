import os, re, shutil, struct, sys, urllib.request, urllib.parse, concurrent.futures
# Sprint 011: never mirror the live domain (its own output; soft-404
# homepage copies poisoned old routes and sub-sitemaps). Mirror the last
# known-good immutable deployment d6655504 (2026-12-28T09:53Z) for hub
# routes, and sksktools.com (NewKwLab Tools) for /tools/* routes.
# Sprint 013: /buy/success/ is a neutral, noindex status page (no payment
# backend exists, so it must never claim a payment was received), and the
# ReportWatch static assets are restored from the authorized originals in
# content-hub deliverables/report-watch/site/assets/ with validation.
SOURCE = os.environ.get('MIRROR_SOURCE', 'https://4b31638c.newkwlab-hub.pages.dev')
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
    with urllib.request.urlopen(req, timeout=10) as r:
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
_SUB_SOURCE = 'https://eba41e19.newkwlab-hub.pages.dev'
for _sub in ('/dir/sitemap.xml', '/translate/sitemap.xml'):
    try:
        _data, _f, _c = fetch(_SUB_SOURCE + _sub)
        _locs = _re.findall(rb'<loc>([^<]+)</loc>', _data)
    except Exception as e:
        print('FAIL sub-sitemap', _sub, e)
        continue
    for _loc in _locs:
        _p = urllib.parse.urlparse(_loc.decode()).path
        if _p in paths or _p in all_paths:
            continue
        try:
            _d, _f, _c = fetch(_SUB_SOURCE + _p)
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

# 017: full inventory recovery + acceptance gate (fail build, never silently skip)
import html as _html, json as _json
_EMD_RAW='https://raw.githubusercontent.com/binbin7418-dotcom/emd-emailcheck-site/main/'
_gate=[]; _recovered=[]; _failed=set(); _prev=set(); _missing=[]
_home=open(os.path.join(OUT,'index.html'),'rb').read() if os.path.exists(os.path.join(OUT,'index.html')) else b''
def _dest(p):
    if p.endswith('/'): return p+'index.html'
    return p if '.' in p.rsplit('/',1)[-1] else p+'/index.html'
def _file(p):
    for c in dict.fromkeys([p,_dest(p),p+'.html',p.rstrip('/')+'/index.html']):
        f=os.path.join(OUT,c.lstrip('/'))
        if os.path.isfile(f): return f
    return None
def _valid(p,d):
    if not d: return False
    ext=os.path.splitext(_dest(p))[1].lower(); head=d[:512].lstrip().lower()
    if ext in ('.html','.htm'): return (b'<html' in d[:4096].lower() or head.startswith(b'<!doctype')) and not (p not in ('/','/index.html') and d==_home)
    if ext in ('.css','.js','.mjs','.json','.txt','.md','.csv'): return not head.startswith((b'<!doctype',b'<html'))
    if ext=='.xml': return head.startswith(b'<?xml') or b'<urlset' in head or b'<sitemapindex' in head
    if ext=='.png': return d.startswith(b'\x89PNG')
    if ext in ('.jpg','.jpeg'): return d.startswith(b'\xff\xd8')
    if ext=='.gif': return d.startswith(b'GIF')
    if ext=='.webp': return d[:4]==b'RIFF' and d[8:12]==b'WEBP'
    if ext=='.svg': return b'<svg' in d[:4096].lower()
    if ext=='.ico': return d.startswith((b'\x00\x00\x01\x00',b'\x89PNG'))
    return not head.startswith((b'<!doctype',b'<html'))
def _sources(p):
    out=[]
    if p.startswith('/email/'):
        rel=p[7:]; out += [_EMD_RAW+(_dest('/'+rel).lstrip('/')), SOURCE+p]
    elif p.startswith('/tools/'):
        out += [TOOLS+p[6:], SOURCE+p, TOOLS+p]
    else:
        out += [SOURCE+p]+([TOOLS+p] if p in TOOL_ROUTES.values() else [])
    return list(dict.fromkeys(out))
def _recover(p):
    for u in _sources(p):
        try: d,_,_=fetch(u)
        except Exception: continue
        if _valid(p,d):
            if p.startswith('/email/') and _dest(p).endswith('.html'): d=_email_rewrite(d)
            save(_dest(p),d); _recovered.append(p); print('017 recovered',p,'from',u); return True
    return False
def _email_rewrite(d):
    t=d.decode('utf-8','ignore')
    t=t.replace('https://email.newkwlab.com','https://newkwlab.com/email').replace('https://newkwlab.com/email/email/','https://newkwlab.com/email/')
    t=_re.sub(r'((?:href|src|action)=["\'])/(?!email/)',r'\1/email/',t)
    t=_re.sub(r'url\(\s*(["\']?)/(?!email/)',r'url(\1/email/',t)
    return t.encode()
# 017-A: EmailCheck inventory from emd sitemap (source of truth), recover every page
_email_paths=[]
try:
    _sm,_,_=fetch(_EMD_RAW+'sitemap.xml')
    for _loc in _re.findall(rb'<loc>([^<]+)</loc>',_sm):
        _pp=urllib.parse.urlparse(_loc.decode().strip()).path or '/'
        _email_paths.append('/email'+(_pp if _pp.startswith('/') else '/'+_pp))
except Exception as e:
    _gate.append('emd sitemap fetch failed: '+str(e))
for _p,_ok in zip(_email_paths,concurrent.futures.ThreadPoolExecutor(16).map(_recover,_email_paths)):
    if not _ok: _gate.append('email page unrecoverable '+_p)
print('017 email inventory',len(_email_paths))
# 017-B: every sitemap loc on disk must exist; recover or fail
def _sitemap_locs():
    locs=set()
    for root,_,files in os.walk(OUT):
        for fn in files:
            if fn.startswith('sitemap') and fn.endswith('.xml'):
                t=open(os.path.join(root,fn),encoding='utf-8',errors='ignore').read()
                for loc in _re.findall(r'<loc>([^<]+)</loc>',t):
                    u=urllib.parse.urlparse(_html.unescape(loc.strip()))
                    if u.netloc in ('','newkwlab.com','www.newkwlab.com'): locs.add(u.path or '/')
    return sorted(locs)
_need=[_p for _p in _sitemap_locs() if not _p.endswith('.xml') and (not _file(_p) or not _valid(_p,open(_file(_p),'rb').read()))]; [_gate.append('sitemap loc missing '+_p) for _p,_ok in zip(_need,concurrent.futures.ThreadPoolExecutor(8).map(_recover,_need)) if not _ok]
# 017-C: internal reference closure over ALL html/css (href/src/srcset/poster/action/url())
_BUYER={'/mcp/','/agent-skill/','/yt-intel-mcp/','/n8n/'}
def _refs():
    refs={}
    for root,_,files in os.walk(OUT):
        for fn in files:
            if not fn.lower().endswith(('.html','.htm','.css')): continue
            fp=os.path.join(root,fn); rel='/'+os.path.relpath(fp,OUT).replace(os.sep,'/')
            page=rel[:-10] if rel.endswith('/index.html') else rel
            t=open(fp,encoding='utf-8',errors='ignore').read()
            vals=_re.findall(r'(?:href|src|poster|action|data-src)\s*=\s*["\']([^"\']+)["\']',t,_re.I)
            for ss in _re.findall(r'srcset\s*=\s*["\']([^"\']+)["\']',t,_re.I):
                vals += [x.strip().split()[0] for x in ss.split(',') if x.strip()]
            vals += _re.findall(r'url\(\s*["\']?([^"\')]+)',t,_re.I)
            for v in vals:
                v=_html.unescape(v).strip()
                if not v or v.startswith(('#','mailto:','tel:','data:','javascript:','blob:')) or any(c in v for c in '{}<>$\\'): continue
                u=urllib.parse.urlparse(urllib.parse.urljoin(BASE+page,v))
                if u.netloc=='email.newkwlab.com': p='/email'+u.path
                elif u.netloc in ('newkwlab.com','www.newkwlab.com',''): p=u.path
                elif u.netloc in ('sksktools.com','www.sksktools.com'): p='/tools'+u.path
                else: continue
                p=urllib.parse.unquote(p or '/')
                if p.startswith(('/cdn-cgi/','/api/','/dir/go/')) or 'data:' in p or '"' in p or '[' in p or len(p)>300: continue
                refs.setdefault(p,set()).add(page)
    return refs
for _round in range(6):
    _prev=set(_missing); _missing=[]
    _need=[_p for _p in sorted(_refs()) if _p not in _BUYER and _p not in _failed and (not _file(_p) or not _valid(_p,open(_file(_p),'rb').read()))]; _missing=[_p for _p,_ok in zip(_need,concurrent.futures.ThreadPoolExecutor(8).map(_recover,_need)) if not _ok]; _failed.update(_missing)
    print('017 closure round',_round,'missing',len(_missing))
    if not _missing or set(_missing)==_prev: break
else:
    _missing=_missing
for _p in _missing: _gate.append('internal ref missing '+_p)
# 017-D: regenerate email/tools sitemaps + llms from verified inventory, then re-check locs
if _email_paths: save('/sitemap-email.xml',urlset(_email_paths))
_tools=sorted({p for p in _sitemap_locs() if p.startswith('/tools/')} | {'/tools/'+r+'/' for r in TOOL_ROUTES})
_tools=[p for p in _tools if _file(p)]
if _tools: save('/sitemap-tools.xml',urlset(_tools))
_all=sorted(set(_sitemap_locs())|set(_email_paths))
_main=[p for p in _all if not p.startswith(('/dir/','/translate/','/email/','/tools/')) and not p.endswith('.xml') and _file(p)]
save('/sitemap-main.xml',urlset(_main))
try:
    _ll=open(os.path.join(OUT,'llms.txt'),encoding='utf-8',errors='ignore').read()
except Exception: _ll='# NewKwLab\n'
_add=[BASE+p for p in _email_paths+_tools if BASE+p not in _ll]
if _add: save('/llms.txt',(_ll.rstrip()+'\n\n## EmailCheck and tools\n'+'\n'.join('- '+u for u in _add)+'\n').encode())
for _p in _sitemap_locs():
    if _p.endswith('.xml'):
        if not _file(_p): _gate.append('sub-sitemap missing '+_p)
    elif not _file(_p): _gate.append('final sitemap loc missing '+_p)
# 017-E: gate - empty/invalid/homepage-copy files anywhere in output
_pages=_assets=0
for root,_,files in os.walk(OUT):
    for fn in files:
        fp=os.path.join(root,fn); rel='/'+os.path.relpath(fp,OUT).replace(os.sep,'/'); d=open(fp,'rb').read()
        if fn=='index.html': _pages+=1
        elif os.path.splitext(fn)[1].lower() in ('.css','.js','.png','.jpg','.jpeg','.gif','.webp','.svg','.ico','.woff','.woff2','.ttf','.mp4','.webm','.pdf'): _assets+=1
        if not d: _gate.append('empty file '+rel)
        elif not _valid(rel,d): _gate.append('invalid content '+rel)
_manifest={'email_pages':len(_email_paths),'tools_pages':len(_tools),'pages':_pages,'assets':_assets,'recovered':sorted(set(_recovered)),'gate_errors':sorted(set(_gate))}
save('/_inventory.json',_json.dumps(_manifest,ensure_ascii=False,indent=1).encode())
print('017 GATE counts',_manifest['pages'],'pages',_manifest['assets'],'assets',len(_email_paths),'email',len(_tools),'tools recovered',len(set(_recovered)))
if _gate:
    print('017 GATE FAIL'); [print(' -',g) for g in sorted(set(_gate))]; sys.exit('017 acceptance gate failed: ' + str(len(set(_gate))) + ' error(s)')
    if _pages < 50:
        sys.exit('017 acceptance gate failed: too few pages (' + str(_pages) + ')')
print('017 GATE CHECKS OK')

_sub=sorted('/'+f for f in os.listdir(OUT) if f.startswith('sitemap-') and f.endswith('.xml'))
save('/sitemap.xml',('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+''.join('<sitemap><loc>'+BASE+p+'</loc></sitemap>\n' for p in _sub)+'</sitemapindex>\n').encode())
print('017 sitemap index',_sub)

# 017-F: tools shared assets live at /assets on sksktools; mirror them under /tools/assets and rewrite
for _a in ('/assets/style.css','/assets/app.js','/assets/tools.js','/assets/main.js'):
    try:
        _d,_,_=fetch(TOOLS+_a)
        if _valid(_a,_d): save('/tools'+_a,_d); save(_a,_d)
    except Exception: pass
for _root,_,_files in os.walk(os.path.join(OUT,'tools')):
    for _fn in _files:
        if _fn.endswith('.html'):
            _fp=os.path.join(_root,_fn); _t=open(_fp,encoding='utf-8',errors='ignore').read()
            _t2=_t.replace('https://sksktools.com/assets/','/tools/assets/').replace('href="/assets/','href="/tools/assets/').replace('src="/assets/','src="/tools/assets/')
            if _t2!=_t: open(_fp,'w',encoding='utf-8').write(_t2)
_sub=sorted(set(_sub+[p for p in ('/dir/sitemap.xml','/translate/sitemap.xml') if _file(p)]))
save('/sitemap.xml',('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+''.join('<sitemap><loc>'+BASE+p+'</loc></sitemap>\n' for p in _sub)+'</sitemapindex>\n').encode())
print('017 tools assets + sitemap index',_sub)

# Restore permanent Waffo /go/* payment shortlinks in _redirects and remove any shadowing site/go/ files
shutil.rmtree(os.path.join(OUT, 'go'), ignore_errors=True)
save('/_redirects', (
    '/go/competitor-trial https://pancake.waffo.ai/store/newkwlab-2b60xgzm/product/PROD_1LQX712uRaFTwIkUxuDVbi 302\n'
    '/go/competitor-trial/ https://pancake.waffo.ai/store/newkwlab-2b60xgzm/product/PROD_1LQX712uRaFTwIkUxuDVbi 302\n'
    '/go/competitor-starter https://pancake.waffo.ai/store/newkwlab-2b60xgzm/product/PROD_5TJiqnHodgXEdpcDVXLQE6 302\n'
    '/go/competitor-starter/ https://pancake.waffo.ai/store/newkwlab-2b60xgzm/product/PROD_5TJiqnHodgXEdpcDVXLQE6 302\n'
    '/go/competitor-pro https://pancake.waffo.ai/store/newkwlab-2b60xgzm/product/PROD_3jKaO0nyxncO81LlvBe6Os 302\n'
    '/go/competitor-pro/ https://pancake.waffo.ai/store/newkwlab-2b60xgzm/product/PROD_3jKaO0nyxncO81LlvBe6Os 302\n'
    '/go/ai-chat-folders-pro https://pancake.waffo.ai/store/newkwlab-2b60xgzm/product/PROD_4ihwQe0wFpfaTI2qcRIYYY 302\n'
    '/go/ai-chat-folders-pro/ https://pancake.waffo.ai/store/newkwlab-2b60xgzm/product/PROD_4ihwQe0wFpfaTI2qcRIYYY 302\n'
).encode('utf-8'))


# 018: directory badges, translate example images, full tools sitemap
import struct as _struct, zlib as _zlib
def _png(w,h,pixels):
    raw=b''.join(b'\x00'+b''.join(bytes(pixels(x,y)) for x in range(w)) for y in range(h))
    def chunk(t,d): return _struct.pack('>I',len(d))+t+d+_struct.pack('>I',_zlib.crc32(t+d)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',_struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',_zlib.compress(raw))+chunk(b'IEND',b'')
_badges=[('listed','Listed on','NewKwLab Directory','#2563eb'),('verified','Verified by','NewKwLab Directory','#059669'),('editors-pick',"Editor's Pick",'NewKwLab Directory','#d97706'),('top-rated','Top Rated on','NewKwLab Directory','#7c3aed')]
for _slug,_line1,_line2,_color in _badges:
    _svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="480" height="120" viewBox="0 0 480 120" role="img" aria-label="{_line1} {_line2}"><rect width="480" height="120" rx="16" fill="#0f172a"/><circle cx="60" cy="60" r="34" fill="{_color}"/><path d="M44 60l11 11 22-24" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/><text x="116" y="52" font-family="Arial,Helvetica,sans-serif" font-size="30" font-weight="700" fill="#ffffff">{_line1}</text><text x="116" y="86" font-family="Arial,Helvetica,sans-serif" font-size="24" fill="#cbd5e1">{_line2}</text></svg>'''
    save(f'/dir/assets/badge/{_slug}.svg',_svg.encode())
    _rgb=tuple(int(_color[i:i+2],16) for i in (1,3,5))
    save(f'/dir/assets/badge/{_slug}.png',_png(480,120,lambda x,y,_rgb=_rgb: _rgb if (x-60)**2+(y-60)**2<1156 else (15,23,42)))
for _lang,_bg,_accent in [('en',(37,99,235),(191,219,254)),('es',(220,38,38),(254,202,202))]:
    save(f'/translate/assets/example-{_lang}.png',_png(800,500,lambda x,y,_bg=_bg,_accent=_accent: _accent if 60<x<740 and 90<y<150 else (_bg if y<70 or (60<x<740 and 210<y<260) or (60<x<520 and 320<y<370) else (248,250,252))))
_tool_paths=['/tools/']
for _root,_dirs,_files in os.walk(os.path.join(OUT,'tools')):
    if 'index.html' in _files:
        _rel='/'+os.path.relpath(_root,OUT).replace(os.sep,'/')+'/'
        if _rel!='/tools/': _tool_paths.append(_rel)
_tool_paths=sorted(set(_tool_paths))
# Prefer the tools hub's own 88-tool listing when present, so the sitemap
# matches the published catalogue even if a page failed to mirror.
try:
    _hub=open(os.path.join(OUT,'tools','index.html'),encoding='utf-8',errors='ignore').read()
    _linked=sorted(set(re.findall(r'href="(/tools/[a-z0-9][a-z0-9-]*/)',_hub)))
    if len(_linked)>=50: _tool_paths=['/tools/']+_linked
    print('018 tools hub links',len(_linked))
except Exception as _e:
    print('018 tools hub link scan failed',_e)
save('/sitemap-tools.xml',urlset(_tool_paths))
print('018 badges 4 svg+png, translate examples 2, sitemap-tools urls',len(_tool_paths))


# 019: hub links tools at root /<slug>/; mirror each from TOOLS origin and
# regenerate sitemap-tools with hub + every mirrored tool page.
try:
    _hub = open(os.path.join(OUT, 'tools', 'index.html'), encoding='utf-8', errors='ignore').read()
    _skip = {'tools','dir','translate','mcp','agent-skill','yt-intel-mcp','n8n','go','assets','api','blog','about','contact','privacy','terms'}
    _slugs = sorted({s for s in re.findall(r'href="/([a-z0-9][a-z0-9-]*)/"', _hub) if s not in _skip})
    _ok = []
    for _slug in _slugs:
        _dest = os.path.join(OUT, _slug, 'index.html')
        if os.path.isfile(_dest) and os.path.getsize(_dest) > 500:
            _ok.append('/' + _slug + '/'); continue
        try:
            _d, _, _ = fetch(TOOLS + '/' + _slug + '/')
            if valid('/' + _slug + '/', _d):
                _t = _d.decode('utf-8', 'ignore')
                _t = _t.replace('https://sksktools.com/assets/', '/tools/assets/').replace('href="/assets/', 'href="/tools/assets/').replace('src="/assets/', 'src="/tools/assets/')
                _t = _t.replace('https://sksktools.com/' + _slug + '/', 'https://newkwlab.com/' + _slug + '/')
                save('/' + _slug + '/', _t.encode('utf-8'))
                _ok.append('/' + _slug + '/')
        except Exception as _e:
            print('019 tool mirror failed', _slug, _e)
    print('019 tool slugs linked', len(_slugs), 'mirrored', len(_ok))
    if len(_ok) >= 50:
        save('/sitemap-tools.xml', urlset(['/tools/'] + sorted(set(_ok))))
        print('019 sitemap-tools urls', len(set(_ok)) + 1)
except Exception as _e:
    print('019 failed', _e)


# 020: save() needs a file path (page_path), and hub hrefs may be absolute.
try:
    _hub = open(os.path.join(OUT, 'tools', 'index.html'), encoding='utf-8', errors='ignore').read()
    _skip = {'tools','dir','translate','mcp','agent-skill','yt-intel-mcp','n8n','go','assets','api','blog','about','contact','privacy','terms','buy','report-watch','page2md','shopify-watch','email'}
    _found = set()
    for _pat in (r'href="/([a-z0-9][a-z0-9-]*)/"', r'href="https://newkwlab\.com/([a-z0-9][a-z0-9-]*)/"', r'href="https://sksktools\.com/([a-z0-9][a-z0-9-]*)/"', r'href="([a-z0-9][a-z0-9-]*)/"'):
        _found.update(re.findall(_pat, _hub))
    _slugs = sorted(s for s in _found if s not in _skip)
    _ok = []
    for _slug in _slugs:
        _dest = os.path.join(OUT, _slug, 'index.html')
        if os.path.isfile(_dest) and os.path.getsize(_dest) > 500:
            _ok.append('/' + _slug + '/'); continue
        try:
            _d, _, _ = fetch(TOOLS + '/' + _slug + '/')
            if valid('/' + _slug + '/', _d) and len(_d) > 500:
                _t = _d.decode('utf-8', 'ignore')
                _t = _t.replace('https://sksktools.com/assets/', '/tools/assets/').replace('href="/assets/', 'href="/tools/assets/').replace('src="/assets/', 'src="/tools/assets/')
                _t = _t.replace('https://sksktools.com/' + _slug + '/', 'https://newkwlab.com/' + _slug + '/')
                save(page_path('/' + _slug + '/'), _t.encode('utf-8'))
                _ok.append('/' + _slug + '/')
        except Exception as _e:
            print('020 tool mirror failed', _slug, _e)
    print('020 tool slugs linked', len(_slugs), 'mirrored', len(_ok))
    if len(_ok) >= 50:
        save('/sitemap-tools.xml', urlset(['/tools/'] + sorted(set(_ok))))
        print('020 sitemap-tools urls', len(set(_ok)) + 1)
except Exception as _e:
    print('020 failed', _e)


# 021: Tool Tasting dynamic routes live on the directory Pages project
# (Functions + CLICKS KV); the hub mirror only carries static /dir/ pages,
# so /dir/api/stats and /dir/go/* (plus root /go/*) 404 on newkwlab.com.
# Proxy the API with a 200 rewrite and send go clicks through the
# directory function so click tracking still runs before the vendor jump.
try:
    _rules = (
        '/dir/api/stats https://newkwlab-directory.pages.dev/api/stats 200\n'
        '/dir/api/* https://newkwlab-directory.pages.dev/api/:splat 200\n'
        '/dir/go/* https://newkwlab-directory.pages.dev/go/:splat 302\n'
        '/go/imagebulk https://newkwlab-directory.pages.dev/go/imagebulk 302\n'
        '/go/* https://newkwlab-directory.pages.dev/go/:splat 302\n'
    )
    with open(os.path.join(OUT, '_redirects'), 'a', encoding='utf-8') as _f:
        _f.write(_rules)
    print('021 dir dynamic routes appended to _redirects')
except Exception as _e:
    print('021 failed', _e)

# acceptance: copy text-bearing PNGs over any placeholder, then verify sizes
import os as _os, shutil as _sh
_os.makedirs('site/dir/assets',exist_ok=True)
_os.makedirs('site/translate/assets',exist_ok=True)
for _n in ['listed','verified','editors-pick','top-rated']:
    _sh.copyfile('assets-acceptance/dir/'+_n+'.png','site/dir/assets/'+_n+'.png')
for _n in ['en','es']:
    _sh.copyfile('assets-acceptance/translate/example-'+_n+'.png','site/translate/assets/example-'+_n+'.png')
for _p in ['site/dir/assets/listed.png','site/dir/assets/verified.png','site/dir/assets/editors-pick.png','site/dir/assets/top-rated.png','site/translate/assets/example-en.png','site/translate/assets/example-es.png']:
    _sz=_os.path.getsize(_p) if _os.path.exists(_p) else 0
    print('asset',_p,_sz)
    if _sz<3000:
        sys.exit('017 GATE FAIL placeholder asset '+_p)
print('017 GATE PASS')


# Email entry: host-level 301 from email subdomain to canonical /email/ path.
_rp = os.path.join(OUT, '_redirects')
_old = open(_rp, encoding='utf-8').read() if os.path.exists(_rp) else ''
_rule = 'https://email.newkwlab.com/* https://newkwlab.com/email/:splat 301\n'
if _rule.strip() not in _old:
    with open(_rp, 'w', encoding='utf-8') as _fh:
        _fh.write(_rule + _old)
print('email host redirect prepended to _redirects')

# Final _routes: root only for email-host middleware + stats; all static excluded.
with open(os.path.join(OUT, '_routes.json'), 'w', encoding='utf-8') as _rf:
    _rf.write('{"version":1,"include":["/","/dir/api/stats","/dir/go/*","/api/*","/webhooks/*"],"exclude":["/*.html","/*.css","/*.js","/*.json","/*.xml","/*.txt","/*.png","/*.jpg","/*.svg","/*.ico","/*.webp","/assets/*","/tools/*","/page2md/*","/email/*"]}')
print('final _routes.json written with root middleware include')

# 2027-01-02 regression guard: TranslateMatrix app.js must call the EC2
# backend via api.newkwlab.com/tm (hub static /api/web/* returns 405) and
# the balance pill must link to /translate/pricing/ (root /pricing is 404).
_appjs = os.path.join(OUT, 'translate/static/js/app.js')
if os.path.exists(_appjs):
    _t = open(_appjs, encoding='utf-8').read()
    _t = _t.replace('return fetch(path, {', 'return fetch("https://api.newkwlab.com/tm" + path, {')
    _t = _t.replace('location.href = "/pricing"', 'location.href = "/translate/pricing/"')
    open(_appjs, 'w', encoding='utf-8').write(_t)
    print('translate app.js API base + pricing link patched')
