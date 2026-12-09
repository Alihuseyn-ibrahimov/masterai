/* Backend ünvanları - TƏK mənbə.
 *
 * API ayrıca subdomendədir (`api.masterai.prdostu.com`): sayt Cloudflare-ə
 * köçəndə (deploy/CLOUDFLARE.md) kök domen yalnız statik faylları verir,
 * API yollarını backend-ə ötürən nginx qalmır. `api.` adı indiki serverdə
 * də işləyir (nginx-masterai.conf-un ikinci bloku), ona görə bu dəyişiklik
 * köçürmədən ƏVVƏL deploy oluna bilər.
 *
 * `localhost`-dan açılanda (fayla iki dəfə klik və ya `python -m
 * http.server`) canlı backend işlədilir - ayrıca staging mühiti yoxdur
 * (bax `masterai/DEPLOY.md`). */

export const API_BASE_URL = 'https://api.masterai.prdostu.com';
export const WS_BASE_URL = 'wss://api.masterai.prdostu.com';

/** `POST /chats/{id}/materials`-dəki backend limiti (server/app.py,
 *  MAX_UPLOAD_BYTES) - client tərəfdə erkən xəbərdarlıq üçün
 *  təkrarlanır, əsl yoxlama backend-dədir. */
export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;

/** Video material limiti (server/app.py, MAX_VIDEO_UPLOAD_BYTES) -
 *  Whisper (Groq) ölçü limiti ilə eynidir, tam dərs yazısı üçün deyil. */
export const MAX_VIDEO_UPLOAD_BYTES = 24 * 1024 * 1024;
