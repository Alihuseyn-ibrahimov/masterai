# Telegram quiz botu

Müəllim Telegram-da yazır: «ilk 3 dərsdən 12 sual». Bot:

1. Notion «Quiz sual bankı»nı MasterAI ilə sinxronlaşdırır (`POST /live/notion/sync`);
2. istənən dərslərin banklarından kumulyativ quiz yığır (`/live/question-sets/cumulative`);
3. `TELEGRAM_QUIZ_CHAT` sinfində canlı sessiya açır (`POST /live/sessions`);
4. PIN, tələbə linki (`qosul.html?pin=`) və proyektor linkini (`sessiyalar.html?sessionId=&chatId=`) göndərir;
5. dəqiqədə bir hesabatı yoxlayır, sessiya bitəndə ortalama, ilk üçlük və ən çox səhv olunan
   sualları yazır. 6 saat ərzində bitməyən sessiya izlənmədən çıxır (`/netice` ilə yenə soruşmaq olar).

**Sessiya bitəndə (2026-12-06):** nəticəyə «Mentor dərsi üçün» bölməsi əlavə olunur
(`GET /live/sessions/{id}/insights`, `server/session_insights.py`): sinfin 60%-dən az aldığı
mövzular (təkrar izah) və hər tələbənin zəif mövzuları (50%-dən az, ən azı bir səhv). Mövzu
Notion-un «Mövzu» sütunudur. Sonra şübhəli suallar ayrıca mesajla gəlir: heç kim düzgün cavab
verməyib (açar səhv ola bilər) və ya bir səhv variant düzgündən çox və yarıdan çox seçilib
(ən azı 3 cavab). Altında «Arxiv et» / «Saxla» düymələri: «Arxiv et» Notion-da Status-u
dəyişir (`POST /live/notion/questions/{key}/status`) və sual növbəti sinxronda bankdan çıxır.
Bunun üçün Notion integration-da **«Update content»** icazəsi açıq olmalıdır, yoxdursa bot
nə edəcəyini deyir. `TELEGRAM_GROUP_CHAT_ID` varsa tələbə qrupuna yalnız ümumi faiz və ilk
üçlük gedir (fərdi səhvlər getmir). Qrupun ID-si: botu qrupa əlavə et, qrupda `/id` yaz.
Qrupda bot başqa heç bir əmrə cavab vermir.

**Tələbə hesabları:** `/devet` sinfin dəvət kodu ilə qeydiyyat linkini verir
(`qeydiyyat.html?code=`, kodu yalnız sinfi yaradan görür - bot həmin müəllim hesabı ilə işləməlidir).
Qeydiyyatdan keçən tələbə sinfə qoşulma İSTƏYİ göndərir; bot dəqiqədə bir yoxlayır və hər yeni
istəyi «Təsdiqlə» / «Rədd et» düyməsi ilə bir dəfə göstərir (`notified` state-də). `/istekler`
gözləyənləri yenidən göstərir. Daxil olmuş tələbə PIN linkini açanda hesabla qoşulur və nəticəsi
tarixçəyə, XP-yə, zəif mövzulara düşür; təhlil mesajı hesabla/qonaq sayını yazır.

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
Əmrlər: `/dersler`, `/netice`, `/devet`, `/istekler`, `/id`, `/help`.

## Təhlükəsizlik

- Yalnız `TELEGRAM_ALLOWED_USER_IDS`-ə cavab verir; başqasına yalnız öz ID-sini deyir.
- Bot MÖVCUD API-ni müəllim hesabı ilə çağırır: müəllimin saytda edə bilmədiyini edə bilmir.
- Token URL-dədir, ona görə `httpx` jurnalı WARNING-ə endirilib (sorğu URL-ləri yazılmır).

## Quraşdırma

`.env`-də `TELEGRAM_*` və `MASTERAI_EMAIL/PASSWORD` (bax `.env.example`), sonra
`bash deploy/rebuild_droplet.sh`: token varsa `masterai-bot` servisi qurulur.
Jurnal: `journalctl -u masterai-bot -f`.

## AI sual qaralamaları (Notion dərs səhifəsindən)

Müəllim bota dərs səhifəsinin Notion linkini yazır: `<link> 9-cu dərs, 10 sual` (say 3-20, defolt 10).
Bot səhifəni Notion API ilə oxuyur (alt səhifələr, məs. «Mentor hazırlığı», OXUNMUR: orada cavablar
var), mətni saytdakı material yükləməsi ilə EYNİ pipeline-dan keçirir (`kind="text"`, fənn qeydi,
30/50/20, keyfiyyət filtri) və hər sualı «Quiz sual bankı»na `Status = Qaralama`, `Açar = ai{N}-{hash}`
ilə yazır. Kod bloku `Kod` sütununa NBSP girinti ilə gedir. Eyni dərsdə eyni mətnli sual (istənilən
statusda) yenidən yazılmır. Hər sual Telegram-a «Təsdiq» / «Arxiv» düyməsi ilə gəlir; sinxron Qaralamanı
banka buraxmır, yəni quizə yalnız təsdiqlənən düşür.

Tələb: integration-da «Insert content» və «Update content» imkanı, dərs səhifəsi integration ilə
paylaşılmış olmalıdır (yoxsa 404). `NOTION_TOKEN` yoxdursa bot bunu deyir. LLM açarları backend-in
`.env`-indən gəlir (bot eyni `EnvironmentFile`-ı işlədir).

## Səhvlərdən ev tapşırığı

Quiz bitəndə, səhv cavab varsa, bot «Ev tapşırığı ver» düyməsi göndərir. Basanda server
(`POST /live/sessions/{id}/followup`) səhv olunan sualları + eyni mövzuların quizdə olmayan suallarını
(10 sual) yeni banka yığır və sinfə 3 günlük ev tapşırığı kimi verir; sinif çatına bildiriş düşür.
Hər tələbənin öz zəif yerləri üçün saytda «Zəif yerlərimi məşq et» (adaptiv test) artıq var.

## Dərsdən əvvəl xatırlatma

Bot dəqiqədə bir yoxlayır: sinfin MasterAI-də planlanmış dərsi (`/chats/{id}/lessons`) və ya `.env`-dəki
sabit cədvəl (`TELEGRAM_LESSON_SCHEDULE=2 19:00,5 19:00`, 1 = bazar ertəsi, Bakı vaxtı)
`TELEGRAM_REMIND_MINUTES` (defolt 60, 0 = söndür) ərzində başlayırsa, müəllimə BİR dəfə yazır:
«Dərsdən əvvəl quiz hazırlayımmı?» + «Son 3 dərsdən quiz» / «Bütün dərslərdən» düymələri (adi quiz
sorğusu ilə eyni axın). `TELEGRAM_GROUP_REMINDER=true` olsa tələbə qrupuna da qısa xəbər gedir.
Xatırladılan açarlar state-də 2 gün saxlanır.

## Konspekt + flashcard (Notion dərsindən)

`<link> 9-cu dərs konspekt` (və ya «kart»): bot səhifənin mətnini (alt səhifələr YOX) sualsız banka
yükləyir (`kind=text`, `skip_questions`), server AI konspekti hazırlayır, bot sonra 15 flashcard sifariş
edir, ikisi hazır olanda önizləmə + «Sinfə dərc et» / «Hələ yox» göndərir. Dərcdən sonra tələbələr
Xülasələr / Kartlarım-da görür və AI tutor dərc olunmuş konspekti mənbə kimi işlədir. Dərc qərarı
müəllimdədir (konspektdə rəqəmsiz uydurma cümləni avtomatik yoxlama tutmur). İş 2 saatda bitməsə bot
deyir və izləməni dayandırır.

## Tələbə kodunun yoxlanması (Docker)

`CODE_CHECKER_ENABLED=true` (şərhsiz) olanda deploy Docker + `python:3.12-slim` quraşdırır
(~600 MB, diskdə 1.5 GB boş yer yoxdursa atlanır). Müəllim tələbənin `.py` faylını bota göndərir,
başlıqda `yoxla <tapşırıq> <tələbənin adı>` yazır; bot faylı `code_checker` sandbox-unda
(şəbəkə yox, 256 MB, 0.5 CPU) tapşırığın testləri ilə yoxlayıb `3/5 (60%)` + kəsilən testləri göndərir.
`/tapsiriqlar` siyahını göstərir; yeni tapşırıq `code_checker/exercises/*.json`. AutoGen rəyi burada YOXDUR
(serverə qoyulmur), bal yalnız testlərdəndir. Bot yalnız icazəli istifadəçilərin faylını qəbul edir.

## Kod tapşırıqları Notion-dan (2026-12-07)

Tapşırığı Notion-da «Kod tapşırıqları» bazasına yazırsan, bot onu hər yoxlamada (60 san keş) özü oxuyur:
deploy və ya botа yazmaq lazım deyil. Sütunlar: `Ad`, `Funksiya`, `Tapşırıq`, `Testlər` (hər sətir
`çağırış => gözlənilən`), `Dərs №`, `Status` (yalnız `Hazır`). Fayl başlığı: `yoxla <Ad> <tələbə>` və ya `yoxla dərs 3 <tələbə>`.
Baza «MasterAI» integration ilə paylaşılmalıdır. Repodakı JSON tapşırıqlar da işləyir.
