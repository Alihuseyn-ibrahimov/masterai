// MasterAI statik saytı - Cloudflare Workers Static Assets.
//
// Fayllar (`web/`) Cloudflare tərəfindən birbaşa verilir; bu skript YALNIZ
// heç bir fayla uyğun gəlməyən sorğuya çağırılır.
//
// NİYƏ `html_handling: "none"`: defolt rejim `/dersim.html`-i `/dersim`-ə
// yönləndirir. Saytın kodu isə səhifəni fayl adından tanıyır
// (`nav.js::activeHref`, `page-shell.js` girişdən sonrakı yol,
// `license.js`) - `.html` itəndə menyu cari bölməni göstərmir və girişdən
// sonra səhifəyə qayıtmaq pozulur. Ona görə fayllar dəqiq adla verilir,
// qovluq ünvanı (`/`) burada `index.html`-ə çevrilir.

export function indexPath(pathname) {
  return pathname.endsWith('/') ? `${pathname}index.html` : null;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const target = indexPath(url.pathname);
    if (target) {
      url.pathname = target;
      const response = await env.ASSETS.fetch(new Request(url, request));
      if (response.status !== 404) return response;
    }
    return new Response('Səhifə tapılmadı', {
      status: 404,
      headers: { 'content-type': 'text/plain; charset=utf-8' },
    });
  },
};
