export async function onRequest(context) {
  const url = new URL(context.request.url);
  if (url.hostname === 'email.newkwlab.com') {
    return Response.redirect('https://newkwlab.com/email/' + url.search, 301);
  }
  return context.next();
}








