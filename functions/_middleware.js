export async function onRequest(context) {
  const url = new URL(context.request.url);
  if (url.hostname === 'email.newkwlab.com') {
    return Response.redirect('https://newkwlab.com/email/' + url.search, 301);
  }
  if (url.pathname.startsWith('/dir/go/')) {
    const target = 'https://newkwlab-directory.pages.dev' + url.pathname.slice(4) + url.search;
    return fetch(target, { method: context.request.method, headers: context.request.headers, redirect: 'manual' });
  }
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/webhooks/')) {
    const target = 'https://api.newkwlab.com/tm' + url.pathname + url.search;
    const init = { method: context.request.method, headers: context.request.headers, redirect: 'manual' };
    if (context.request.method !== 'GET' && context.request.method !== 'HEAD') {
      init.body = context.request.body;
    }
    return fetch(target, init);
  }
  return context.next();
}
