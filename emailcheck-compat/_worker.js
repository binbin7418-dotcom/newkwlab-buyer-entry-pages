const ORIGIN = 'https://b6af5d8e.emailcheck-api.pages.dev';
const CORS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, POST, HEAD, DELETE, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type, Accept, Authorization, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID',
  'Access-Control-Expose-Headers': 'Mcp-Session-Id, MCP-Protocol-Version'
};
export default {
  async fetch(request) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, '') || '/';
    if (request.method === 'OPTIONS') return new Response(null, {status: 204, headers: CORS});
    if (request.method === 'HEAD') {
      return new Response(null, {status: 200, headers: {...CORS, 'Content-Type': 'application/json'}});
    }
    if (request.method === 'DELETE' && (path === '/mcp' || path === '/')) {
      return new Response(JSON.stringify({ok: true, closed: true}), {status: 200, headers: {...CORS, 'Content-Type': 'application/json'}});
    }
    const target = ORIGIN + url.pathname + url.search;
    const init = {method: request.method, headers: request.headers, redirect: 'manual'};
    if (!['GET', 'HEAD'].includes(request.method)) init.body = request.body;
    const resp = await fetch(target, init);
    const headers = new Headers(resp.headers);
    for (const [k, v] of Object.entries(CORS)) headers.set(k, v);
    return new Response(resp.body, {status: resp.status, statusText: resp.statusText, headers});
  }
};
