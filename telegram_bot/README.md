# Telegram quiz botu

Müəllim Telegram-da yazır: «ilk 3 dərsdən 12 sual». Bot:

1. Notion «Quiz sual bankı»nı MasterAI ilə sinxronlaşdırır (`POST /live/notion/sync`);
2. istənən dərslərin banklarından kumulyativ quiz yığır (`/live/question-sets/cumulative`);
3. `TELEGRAM_QUIZ_CHAT` sinfində canlı sessiya açır (`POST /live/sessions`);
4. PIN, tələbə linki (`qosul.html?pin=`) və proyektor linkini (`sessiyalar.html?sessionId=&chatId=`) göndərir;
5. dəqiqədə bir hesabatı yoxlayır, sessiya bitəndə ortalama, ilk üçlük və ən çox səhv olunan
   sualları yazır. 6 saat ərzində bitməyən sessiya izlənmədən çıxır (`/netice` ilə yenə soruşmaq olar).

Sessiyanı **müəllim özü başladır** (proyektor ekranında «Başlat»): tələbələrin qoşulmasını
gözləmək lazımdır, bot bunu bilə bilməz.

## Mətn

| Yazırsan | Dərslər |
|---|---|
| `ilk 3 dərsdən quiz` | 1, 2, 3 |
| `2-3 dərs`, `2-dən 4-ə` | aralıq |
| `3-cü dərsə qədər` | 1..3 |
| `2 və 5-ci dərs` | 2, 5 |
| `son 2 dərs` | Notion-da sualı olan son iki dərs |
| `bütün dərslər` | hamısı |

`N sual` sayı verir (3-30, defolt 12). Notion-da «Hazır» sualı olmayan dərs atlanır və bot bunu deyir.
Əmrlər: `/dersler`, `/netice`, `/id`, `/help`.

## Təhlükəsizlik

- Yalnız `TELEGRAM_ALLOWED_USER_IDS`-ə cavab verir; başqasına yalnız öz ID-sini deyir.
- Bot MÖVCUD API-ni müəllim hesabı ilə çağırır: müəllimin saytda edə bilmədiyini edə bilmir.
- Token URL-dədir, ona görə `httpx` jurnalı WARNING-ə endirilib (sorğu URL-ləri yazılmır).

## Quraşdırma

`.env`-də `TELEGRAM_*` və `MASTERAI_EMAIL/PASSWORD` (bax `.env.example`), sonra
`bash deploy/rebuild_droplet.sh`: token varsa `masterai-bot` servisi qurulur.
Jurnal: `journalctl -u masterai-bot -f`.
