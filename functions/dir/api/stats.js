// Tool Tasting stats live on the directory Pages project (CLICKS KV).
// The hub mirror only carries static /dir/ pages and Pages _redirects
// cannot proxy to an external origin, so forward the request here.
export async function onRequestGet(context) {
  const url = new URL(context.request.url);
  const upstream = 'https://newkwlab-directory.pages.dev/api/stats' + url.search;
  const res = await fetch(upstream, { headers: { accept: 'application/json' } });
  const body = await res.text();
  return new Response(body, {
    status: res.status,
    headers: {
      'content-type': res.headers.get('content-type') || 'application/json',
      'cache-control': 'no-store',
    },
  });
}
