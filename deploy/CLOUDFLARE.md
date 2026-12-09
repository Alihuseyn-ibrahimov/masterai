# DigitalOcean-dan Cloudflare-ə keçid

Plan: https://claude.ai/artifact/5Rx9Ln677kpWoqTgjDDNP1 (2026-12-09, istifadəçi
«konteyner + Browser Rendering» variantını seçdi).

| Mərhələ | Nə | Vəziyyət |
|---|---|---|
| 1 | Statik sayt (`web/`) Cloudflare Workers Static Assets-ə | bu sənəd |
| 2 | Backend (FastAPI) Cloudflare Containers-ə, SQLite → Litestream → R2 | gözləyir |
| 3 | `uploads/`, backup, Egress → R2; cron → Worker Cron; Telegram botu | gözləyir |
| 4 | Köçürmə günü: data, DNS, droplet silinir | gözləyir |
| 5 | Chrome/Selenium → Cloudflare Browser Rendering | gözləyir |

## Mərhələ 1 - statik sayt

Pages yox, **Workers Static Assets** işlədilir (Cloudflare yeni layihələrə
bunu tövsiyə edir və statik fayl sorğuları pulsuzdur). Səbəb həm də
`html_handling: "none"`-dur: Pages `/dersim.html`-i `/dersim`-ə yönləndirir,
saytın kodu isə səhifəni fayl adından tanıyır (menyu, girişdən sonra qayıdış,
lisenziya yoxlaması). Bunu Pages-də söndürmək olmur.

Fayllar:
- `cloudflare/site/wrangler.jsonc` - `web/`-i birbaşa verir, build addımı yoxdur.
- `cloudflare/site/worker.js` - yalnız `/` → `index.html` və 404.
- `web/_headers` - şriftlər 30 gün keşlənir; qalan hər şey Cloudflare defoltu ilə
  hər dəfə yoxlanır (nginx-dəki `no-cache` ilə eyni).
- `web/.assetsignore` - `tests/` və `README.md` yüklənmir.
- `.github/workflows/deploy-web.yml` - `main`-ə `web/` dəyişikliyi düşəndə deploy.
  Açarlar yoxdursa heç nə etmir.

API artıq `api.masterai.prdostu.com`-dadır (`config.js`). Bu ad indiki
nginx-də də işləyir, yəni bu dəyişiklik köçürmədən əvvəl canlı serverə deploy
oluna bilər və olmalıdır: sayt Cloudflare-ə keçəndə kök domen API vermir.

### Sənin addımların (bir dəfə)

1. Cloudflare hesabında `prdostu.com` domeni olmalıdır (DNS Cloudflare-də).
   Yoxdursa: «Add a domain» → registratorda NS qeydlərini Cloudflare-inkilərə
   dəyiş. Mövcud A qeydlərini (masterai, api.masterai) Cloudflare özü köçürür;
   yoxla ki, ikisi də 165.227.146.164-ə baxır və «DNS only» (boz bulud) qalsın,
   yoxsa WebSocket və certbot-un yenilənməsi pozula bilər.
2. API token: «My Profile → API Tokens → Create Token → Edit Cloudflare Workers»
   şablonu. Account ID panelin sağındadır.
3. GitHub repo → Settings → Secrets → Actions: `CLOUDFLARE_API_TOKEN`,
   `CLOUDFLARE_ACCOUNT_ID`.
4. Actions → deploy-web → «Run workflow». Sayt `masterai-web.<hesab>.workers.dev`
   ünvanında açılır: giriş, «Bu gün», canlı quiz yoxlanır (API canlı backend-dir).
5. Hər şey qaydasındadırsa: Workers → masterai-web → Settings → Domains →
   «Add Custom Domain» → `masterai.prdostu.com`. Cloudflare köhnə A qeydini
   əvəz edir. Bundan sonra kök domen saytı Cloudflare-dən verir, API
   `api.`-dən DO-da qalır (Mərhələ 2-yə qədər).

Geri qaytarmaq: Custom Domain-i sil və `masterai` A qeydini yenidən
165.227.146.164-ə yaz.

**Tələ:** canlı serverdə `config.js` dəyişməmiş köhnə sayt kök domeni API
kimi çağırır. Custom Domain-dən ƏVVƏL bu PR serverə deploy olunmalıdır, yoxsa
keşdə köhnə `config.js` olan brauzer bir müddət API-ni Cloudflare-də axtarar.
Fayllar `no-cache` ilə verilir, yəni növbəti açılışda düzəlir.
