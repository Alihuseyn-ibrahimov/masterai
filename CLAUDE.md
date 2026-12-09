# MasterAI — operativ təlimat

Dövlət qulluğu və magistratura imtahanlarına hazırlaşan tələbələr üçün: dərs
materialını (sayt linki, PDF, şəkil) yükləyir → AI ondan MCQ test sualları
çıxarır → şəxsi/qrup çatında dostlarla birgə canlı "quiz" kimi həll edilir.

**Status: canlı və real istifadəyə hazır.** «Qrup çatı = sinif» dəyişikliyi 2026-09-12-də deploy olundu (qoşulma dəvət kodu + müəllim təsdiqi ilədir). **PIN 2026-10-30-da qayıtdı** (istifadəçi qərarı): hesabsız tələbə `qosul.html`-də PIN və ya `qosul.html?pin=...` linki ilə ad yazıb qonaq kimi qoşulur, bax «PIN ilə qonaq qoşulması». `https://masterai.prdostu.com`
— DigitalOcean VPS-də (HTTPS, systemd, nginx). Backend + statik sayt, hər
ikisi deploy olunub.

**Test dəsti: 2917 pytest (Docker sandbox-un 4 testi daxil; torch, CrewAI, AutoGen və NeMo testləri öz mühitlərində, burada keçilir; tesseract-sız sandbox-da lövhə OCR testi düşür) + 447 Node testi** (`masterai/` daxilində vahid
run: `.venv/bin/python -m pytest -q`, JS üçün `node --test web/tests/*.test.js`).
Rəqəm 2026-12-09-da yoxlanılıb — bu sətir köhnələndə YENİLƏ, köhnə rəqəm
sənədə etibarı azaldır (əvvəl burada aylarla "263 test" yazılı qalmışdı).

Uc-uca real axın təsdiqlənib: qeydiyyat → qrup çatı → mesajlaşma (WS) →
material yükləmə → AI sual generasiyası → quiz həlli → xallandırma.
Flutter app (`app/`) ARXİVDƏDİR — yerini statik sayt tutub (bax
"Veb-first keçidi"). Brainstorming skill-i ilə alt-sistemlərə bölünür,
hər biri öz spec-i ilə (`docs/superpowers/specs/`).

## Arxitektura

`dildostu/` layihəsinin sınanmış naxışı əsas götürülür (Flutter app + FastAPI
backend, `prdostu.com` alt-domenə DigitalOcean deploy, provider fallback
zənciri). `pipeline/` və `server/` eyni `masterai/` kök venv-ini paylaşır
(bax `requirements.txt`, `.venv/`) — `server/` birbaşa `pipeline/`-i idxal edir.

| Alt-sistem | Nədir | Vəziyyət |
|---|---|---|
| AI sual generasiya pipeline-ı (`pipeline/`) | Material ingestion (sayt/PDF/şəkil) + LangChain LCEL + MCQ çıxarılması | ✅ Tamamlandı (57 test) |
| Backend skeleti: Auth + Data modeli (`server/`) | Email+şifrə auth (bcrypt+JWT), 6 cədvəllik DB sxemi, minimal FastAPI | ✅ Tamamlandı (63 test) |
| Əsas çat: mesajlaşma+WebSocket | `messages` cədvəli, `POST/GET /chats`, `WS /ws/chat/{id}` (real-time mətn, broadcast) | ✅ Tamamlandı (29 test) |
| AI Quiz Orkestrasiyası (Faza B) | Növbəli sual axını (`chat_quiz_sessions`), 45san timeout+erkən keçid, `POST /quiz/start`, WS "answer" tipi, xal | ✅ Tamamlandı (34 test) |
| Dostluq/sosial qraf endpoint-ləri | `POST/GET /friends/requests`, accept/decline/cancel, `GET /friends`, unfriend. `POST /chats` (direct) dostluq şərtinə bağlıdır | ✅ Tamamlandı (45 test) |
| Material yükləmə endpoint-i | `POST/GET /chats/{id}/materials`, `asyncio.to_thread` ilə fon emalı (pipeline→sual+sistem mesajı) | ✅ Tamamlandı (21 test) |
| ~~Flutter app (`app/`)~~ | **ARXİV — əvəzlənib** (2026-09-09). Release imzalama açarı yoxdur, Play Store-a dərc olunmayıb → real tələbəyə çatmaq yolu YOX idi. Kod silinməyib | 🗄️ Arxiv, bax `app/README.md` |
| **Veb sayt (`web/`)** | Statik HTML+CSS+vanilla JS, build addımı YOXDUR. Bütün 18 səhifə: açılış, auth, çat+quiz, ev tapşırıqları, tarixçə, nişanlar, müəllim konsolu, canlı sessiya (çatdan), hüquqi səhifələr | ✅ Kod hazır, real backend-lə uc-uca sınaq gözlənilir |
| n8n/MCP admin avtomatlaşdırması | Uğursuz material→Telegram bildirişi VƏ gündəlik statistika — HƏR İKİSİ aktiv, n8n.prdostu.com-da | ✅ Tamamlandı (14 test + 2 aktiv real workflow) |
| Deploy | DigitalOcean (`<SERVER_IP>`, dildostu/masternr1 ilə eyni VPS), `https://masterai.prdostu.com`, systemd+nginx+certbot HTTPS | ✅ Tamamlandı — canlı, real `curl`+n8n icrası ilə təsdiqlənib |
| Canlı Sinif Sessiyası (Kahoot-tərzi, Faza 1 — Master NR 1 pilotu üçün) | Müəllim veb host konsolu + tələbə qoşulması. **PIN axını 2026-09-11-də silindi** — sessiya qrup çatına bağlıdır (bax «Qrup çatı = sinif»), `docs/superpowers/specs/2026-09-07-masterai-live-classroom-design.md`, `.planning/2026-09-07-masterai-live-classroom/` | ✅ Tam uc-uca REAL test edilib (host+tələbə, real AI sualları, real PIN, sessiya hesabatı) — bax aşağı "Canlı Sinif Sessiyası" bölməsi |
| Ev Təkrarı Rejimi (Faza 2 — asinxron fərdi məşq) | Müəllim tapşırıq təyin edir (veb+mobil, `is_teacher` bayrağı) → tələbə "Tapşırıqlarım"da öz sürəti ilə həll edir → müəllim hesabatda görür, `docs/superpowers/specs/2026-09-07-masterai-homework-mode-design.md`, `.planning/2026-09-07-masterai-homework-mode/` | ✅ Tam uc-uca REAL test edilib (təyin→görmə→həll→hesabat) — bax aşağı "Ev Təkrarı Rejimi" bölməsi |
| Fərdi tələbə tarixçəsi (Faza 3 — canlı sessiya + ev tapşırığı birləşmiş tarixçə) | Tələbə "Mənim tarixçəm"də öz keçmiş nəticələrinə baxır, müəllim istənilən tələbəni seçib eynisini görür, `.planning/2026-09-07-masterai-student-history/` | ✅ Tam uc-uca REAL test edilib — bax aşağı "Fərdi tələbə tarixçəsi" bölməsi |
| Çox-müəllimli idarəetmə (Faza 4 — `is_admin` rolu) | Admin (ayrıca `is_admin` bayrağı) tətbiq daxilindən e-poçtla başqa istifadəçini müəllim edir/çıxarır, hazırkı müəllimlərin siyahısını görür — VPS-də əl ilə skript artıq lazım deyil, `.planning/2026-09-07-masterai-multi-teacher-management/` | ✅ Tam uc-uca REAL test edilib — bax aşağı "Çox-müəllimli idarəetmə" bölməsi |
| Sual redaktə/təsdiq ekranı (Faza 5 — mövcud sualları düzəlt/sil) | Müəllim veb host konsolunda hər sual bankının suallarını görüb mətn/variant/düzgün cavab/izahı redaktə edir və ya silir (əlavə etmə/məcburi təsdiq bu fazaya daxil deyil), `.planning/2026-09-07-masterai-question-edit/` | ✅ Tam uc-uca REAL test edilib — bax aşağı "Sual redaktə/təsdiq ekranı" bölməsi |
| Vizual dizayn yenilənməsi | `google_fonts` (Nunito+Inter), `ThemeExtension<AppSubjectColors>` (6 fənn aksent rəngi), işıq/tünd rejim, canlı sessiya/həll ekranlarının "enerjili" gücləndirilməsi, `docs/superpowers/specs/2026-09-08-masterai-visual-design-refresh.md`, `.planning/2026-09-08-masterai-visual-design/` | ✅ Phase 1-4 REAL test edilib. Phase 5 (animasiya) kodca hazır, son real təsdiqi gözlənilir |
| Nailiyyət nişanları + Liderlik lövhəsi (Faza 6) | 5 tənbəl-hesablanan nişan (`GET /badges/me`) + hər qrup çatı üçün ev tapşırığı xallarına görə liderlik lövhəsi (`GET /chats/{id}/leaderboard`), `docs/superpowers/specs/2026-09-08-masterai-badges-leaderboard-design.md`, `.planning/2026-09-08-masterai-badges-leaderboard/` | ✅ Tam uc-uca REAL test edilib — bax aşağı "Nailiyyət nişanları + Liderlik lövhəsi" bölməsi |
| Canlı sessiya fərdi tempo (sinxron model ləğvi) | Hər tələbə öz "Növbəti sual" düyməsi ilə öz sürəti ilə irəliləyir, müəllim ÜMUMİ vaxt limiti (1-10 dəqiqə) təyin edir, `.planning/2026-09-08-masterai-live-session-pacing/` | ✅ Tam uc-uca REAL test edilib — bax yuxarı "Canlı Sinif Sessiyası" bölməsi |
| İngestion keyfiyyəti (link JS-render) + sual sayı seçimi | Müəllim hər material yükləməsində ÜMUMİ sual sayını (3-30) təyin edir, JS-render olunan saytlar (SPA) universal gözləmə ilə oxunur, sayt UI naviqasiyası sual generasiyasından xaric edilir, `docs/superpowers/specs/2026-09-08-masterai-ingestion-question-count-design.md`, `.planning/2026-09-08-masterai-ingestion-question-count/` | ✅ Tam uc-uca REAL test edilib (VPS-də) — bax aşağı "İngestion keyfiyyəti" bölməsi |

## MasterAI Classroom (3 həftəlik aylıq layihə, 2026-10-31-dən)

Platforma quiz alətindən tam dərs platformasına çevrilir: canlı video
dərs (LiveKit Cloud), dərs səsindən AI konspekt/quiz, tələbə kabineti,
sinifdə QR davamiyyət, kursun AI tutoru, 5-ci ayın mövzuları
(PyTorch, QLoRA, serving, CrewAI, AutoGen, Guardrails). Plan:
https://claude.ai/artifact/TmmBWUFsYSFDjJpH7Wcm9R — hər gün bir PR.

**Gün 1 — dərs cədvəli + davamiyyət.** `server/lesson_store.py`
(`lessons.db`, `LESSONS_DB_PATH`): dərs bir qrup çatına bağlıdır,
`scheduled → live → ended`, vaxt UTC saxlanır. Davamiyyət (dərs,
istifadəçi) cütü üçün BİR sətirdir (bax «təkrarlanan iştirakçı»).
Marşrutlar QƏSDƏN köhnə köklər altındadır (`/chats/{id}/lessons`,
`/me/lessons`, `/live/lessons/...`) — canlı nginx faylı yenilənmir.
Veb: `dersler.html` (hər iki rol); nav-da tələbədə «Xülasələr»,
müəllimdə «Sessiyalar» bölməsinin yerini aldı (səhifədən linklə
açılırlar). `rebuild_droplet.sh` köhnə `.env`-ə çatışmayan
`LESSONS_DB_PATH` sətrini əlavə edir: yoxsa baza `data/`-dan kənarda
yaranar və backup onu görməzdi.

**Gün 2 — canlı video (LiveKit Cloud).** `server/video.py` LiveKit
giriş tokenini PyJWT ilə özü imzalayır (SDK paketi lazım deyil);
`POST /me/lessons/{id}/video` yalnız canlı ONLAYN dərsə verir, tələbə
üçün eyni zamanda davamiyyətdir, müəllim `roomAdmin`-dir. Açarlar
`.env`-də (`LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`);
yoxdursa 503. Media LiveKit-dən keçir, VPS-ə yük düşmür. Veb:
`dars.html?id=N` (plitələr, mikrofon/kamera/ekran, müəllimdə «Dərsi
bitir»). Klient kitabxanası REPODADIR (`web/assets/vendor/`, CDN yox):
build addımı yoxdur və CDN-in düşməsi dərsi dayandırmır. Bu sandbox-da
LiveKit serveri işlədilə bilmədi — real video axını produksiyada
sınanmalıdır.

**Gün 3 — dərs səsi → mətn (Whisper).** Müəllim dərs otağında «Səsi
yaz» basır; `assets/js/lesson-recorder.js` YALNIZ müəllimin mikrofonunu
~5 dəqiqəlik MÜSTƏQİL hissələrlə yazır (hər hissə üçün yeni
MediaRecorder: hər fayl başlığı olan tam fayldır, bir hissə itsə dərs
itmir) və `POST /live/lessons/{id}/audio` (`seq` + fayl, ≤24 MB) ilə
göndərir. Server fonda `pipeline/transcribe.py` ilə Groq Whisper-ə
(`GROQ_WHISPER_MODEL`, defolt `whisper-large-v3`, `language=az`)
verir, mətni `lesson_transcripts`-ə yazır, səs faylını SİLİR.
Bitmiş dərsə də hissə qəbul olunur (son hissə yolda ola bilər); eyni
`seq` yenidən göndərilsə sətrin yerinə yazılır, ona görə səhifə
yenilənəndə nömrələmə serverdəki son `seq`-dən davam edir. Müəllim
mətni `dersler.html`-də «Dərs mətni» ilə görür. Brauzerdə saxta
transkriptorla uc-uca sınanıb (3 hissə, sıra ilə); real Whisper və
Azərbaycan dilində keyfiyyət produksiyada yoxlanmalıdır.

**Gün 4 — dərs mətnindən konspekt + quiz.** «Dərs mətni» panelində
(mətn ≥300 simvol) müəllim fənn və sual sayı seçir →
`POST /live/lessons/{id}/question-set`. Transkript `uploads/lessons/`-a
`.txt` kimi yazılır və MÖVCUD sual bankı axınına `kind="text"` ilə
verilir (`pipeline/ingestion/text_extractor.py`): çətinlik bölgüsü
(30/50/20), keyfiyyət filtri, redaktə, xülasə və dərc üçün ikinci yol
YAZILMADI. Bank dərsə `lessons.question_set_id` ilə bağlanır; hazır
bank da «Yenidən hazırla» ilə təzədən yaradıla bilər (köhnəsi banklarda
qalır), yalnız hazırlanan bankın üstünə 409. Brauzerdə saxta
generatorla uc-uca sınanıb (forma → bank → suallar → konspekt).

**Gün 5 — tələbə kabineti.** Hər dərsin öz səhifəsi var:
`dersim.html?id=N` (hər iki rol, «Dərslər» kartındakı «Dərs səhifəsi»).
Bir sorğu: `GET /me/lessons/{id}/cabinet` → dərs, konspekt, quiz, şəxsi
qeyd. Konspekt və quiz tələbəyə YALNIZ müəllim verəndən sonra görünür:
konspekt bu sinfə dərc olunmalı, dərsin bankı bu sinfə tapşırıq kimi
təyin olunmalıdır (yeni cədvəl yox - mövcud `summaries` və
`homework_assignments` dərsin `question_set_id`-si ilə süzülür).
Müəllim «Dərs mətni» panelindəki «Tələbələrə göndər» ilə ikisini bir
düymədə edir; təkrar basmaq ikinci tapşırıq yaratmır. Şəxsi qeyd
`lesson_notes`-dadır (dərs+istifadəçi = bir sətir, ≤20 000 simvol, boş
mətn sətri silir), `PUT /me/lessons/{id}/note`; `note-autosave.js`
yazmaq dayananda saxlayır, səhifə gizlənəndə dərhal, xətada özü-özünə
təkrar sorğu GÖNDƏRMİR. Brauzerdə saxta AI ilə uc-uca sınanıb.

**Gün 6 — sinifdə QR davamiyyət.** Canlı sinif dərsində müəllim
«QR davamiyyət» basır: proyektorda böyük QR (`GET /live/lessons/{id}/qr`,
SVG serverdə `segno` ilə, `<img>` içində göstərilir) və «N / M tələbə».
Kod bazada SAXLANMIR: `server/attendance_qr.py` onu dərs ID-si + 30
saniyəlik pəncərədən HMAC ilə törədir (açar JWT açarıdır), cari və
əvvəlki pəncərə keçərlidir. Yəni kodun şəklini dosta göndərmək ~1
dəqiqədən sonra işləmir. QR `SITE_URL/dersim.html?id=N&qr=KOD` açır
(`SITE_URL` defolt produksiya, lokal sınaqda dəyişdir). Sinif dərsində
`POST /me/lessons/{id}/attend` artıq KODSUZ 403 verir (köhnə «Dərsə
qoşul» düyməsi evdən də basılırdı), üsul `qr`. Müəllim davamiyyət
siyahısında hər tələbəni əl ilə «Gəlib»/«Sil» edir (`manual`).
Daxil olmamış tələbə: `requireLogin` səhifəni `sessionStorage`-a yazır,
girişdən sonra ora qayıdır (`next-path.js`, yalnız `ad.html?...` - açıq
redirect yoxdur). Brauzerdə uc-uca sınanıb (skan → giriş → davamiyyət,
köhnə kod → xəta, əl ilə silmə).

**Gün 7 — lövhə şəkli → mətn.** «Dərs mətni» panelində «Lövhə şəkli
əlavə et» (telefonda kamera açılır) → `POST /live/lessons/{id}/board`
→ fonda `pipeline/board_ocr.py` (EXIF istiqaməti, boz, ≤2400 px,
tesseract `aze+eng`) → mətn «Lövhədən:» başlığı ilə `lesson_transcripts`-ə
yazılır, şəkil SİLİNİR. Lövhə sətirləri `seq >= 1000`-dir
(`BOARD_SEQ_START`, nömrə kilid altında seçilir), səs hissələri 0-999 -
ona görə `dars.html` səs nömrələməsini yalnız `kind == "audio"`
sətirlərindən davam etdirir. Mətn səsdən sonra gəlir və quiz/konspekt
ikisini birlikdə görür. Səbəb: sinif dərsində səs çox vaxt yazılmır.
Sintetik «yan» telefon şəklində ə/ö/ü düzgün oxundu; real lövhə
produksiyada yoxlanmalıdır. Eyni PR-da menyuda «Sual bankları» →
«Quiz yarat» (istifadəçi dərsdən asılı olmayan quiz bölməsini tapmırdı).

**Gün 8 — AI tutor (RAG).** `tutor.html` (dərs səhifəsindən
`?lesson=N` ilə, «Dərslər»dən ümumi). `POST /me/tutor/ask` →
`pipeline/rag.py`: mənbələr ~800 simvolluq parçalara bölünür, BM25 ilə
sıralanır (embedding YOX: Groq vermir, model 1 nüvəli serverə ağırdır),
ən uyğun 4 parça nömrələnib LLM-ə gedir, cavab [n] istinadlı olur.
Azərbaycan dili üçün: `I→ı`, `İ→i` kiçiltmə və sözü ilk 6 hərfə kəsmə
(«Konstitusiyasının» = «Konstitusiya»). Heç bir söz üst-üstə düşmürsə
LLM çağırılmır; model `MATERIALDA_YOXDUR` yazırsa tələbə «tapmadım»
görür. Mənbələr YALNIZ tələbənin öz siniflərindən: keçilmiş (scheduled
olmayan) dərslərin mətni + sinfə DƏRC olunmuş konspektlər; dərc
olunmamış konspekt və başqa sinif düşmür. İstifadəçi üzrə 10 dəqiqədə
20 sual (429). Saxta LLM ilə brauzerdə sınanıb. **Produksiyada real AI ilə yoxlanılıb
(2026-10-31, gün 9 ilə birlikdə): cavab, mənbə və «Məni yoxla» düzgün işləyir.**

**Gün 9 — tutor agentə çevrildi (LangGraph).** `pipeline/tutor_graph.py`:
`classify → contextualize → retrieve → answer | make_quiz | not_found`,
`offtopic` ayrıca qol. Niyyət AÇAR SÖZLƏRLƏ təyin olunur (LLM yox):
«məni yoxla», «test ver» → quiz; yalnız salam/təşəkkür → offtopic (LLM
çağırılmır). Quiz bir MCQ-dur (5 variant, JSON, `TutorQuiz` validasiyası;
pozuq JSON → «tapmadım»); mövzusuz «Məni yoxla» materialdan təsadüfi
yer seçir. Söhbəti server SAXLAMIR: brauzer son 6 addımı `history` kimi
göndərir. Davam sualına əvvəlki sual YALNIZ açıq bağlayıcı ilə qoşulur
(«Bəs ...», «Onun ...»): qısa müstəqil sual («fotosintez nədir») qoşulsa,
əvvəlki mövzunun mətni tapılar və tutor əlaqəsiz cavab verərdi - bu
brauzer sınağında tutuldu. Cavab `kind` sahəsi daşıyır (`answer`,
`quiz`, `not_found`, `offtopic`, `no_material`), köhnə sahələr qalır.

**Gün 10 — çox agentli sual yoxlaması + LangSmith.**
`pipeline/review_team.py` (LangGraph): **Fakt yoxlayıcı** (hər sual üçün
BM25 ilə materialdan 2 parça, cavab təsdiqlənirmi) və **Metodist**
(forma: birmənalılıq, ikinci doğru variant, ipucu) PARALEL işləyir,
`merge` rəyləri birləşdirir, problemli sual varsa **Redaktor** düzəliş
təklif edir. Çağırışlar 8 suallıq paketlərlədir. Agent suala cavab
verməyibsə verdikt `unchecked`-dir, «qaydasındadır» YOX. Nəticə
sualları DƏYİŞMİR: `suallar.html`-də «AI ilə yoxla» → kartda qeyd +
«Təklifi tətbiq et» (mövcud `PATCH /live/questions/{id}`). Rəylər
`question_sets.db`-dədir (`question_set_reviews`, `question_reviews`);
sual redaktə/silinəndə onun rəyi silinir. Marşrutlar
`POST/GET /live/question-sets/{id}/review` (fon işi, 409 təkrar).
**LangSmith:** `complete_with_fallback_detail` `@traceable`-dır,
LangGraph özü iz verir; `.env`-də `LANGSMITH_TRACING=true` +
`LANGSMITH_API_KEY` olmasa heç nə göndərilmir (izdə dərs mətni olur).
Brauzerdə tapılan səhv: «Təklifi tətbiq et»dən sonra `reload()` AI
rəyini yeniləmirdi, kart köhnə qeydi göstərirdi.

**Gün 11 — müəllim MCP serveri.** `teacher_mcp/server.py` (FastMCP,
stdio): müəllim Claude Desktop-dan 11 alətlə işləyir - siniflər, dərs
planla, dərs mətni, dərsdən quiz, davamiyyət, banklar, AI yoxlama,
konspekt, ev tapşırığı. Server MÜƏLLİMİN KOMPÜTERİNDƏ işləyir və
MÖVCUD REST API-ni müəllimin öz tokeni ilə çağırır (`MASTERAI_TOKEN` və
ya `MASTERAI_EMAIL`/`_PASSWORD`, `MASTERAI_API`): yeni icazə yolu yox,
VPS və nginx dəyişmir. Testlər alətləri real FastAPI tətbiqinə qarşı
çağırır (TestClient httpx.Client kimi verilir); real stdio klienti ilə
lokal backend-ə qarşı da sınanıb. Quraşdırma: `teacher_mcp/README.md`.
WhatsApp/n8n bu gündə YOXDUR: n8n köhnə serverlə getdi, WhatsApp Meta
Business hesabı və tələbə telefon nömrələri tələb edir.

**Gün 12 — açılış səhifəsi Classroom üçün.** `index.html` artıq yalnız
quiz alətini təsvir etmir: hero «Dərs keçin, qalanını AI hazırlasın»,
hero şəklində material yerinə DƏRSİN SƏS YAZISINDAN parça, «Nə edir»
6 bənd (video, səs → mətn, konspekt+quiz, QR, AI tutor, AI yoxlama
komandası), «Necə işləyir» 4 addım (planla → keç → AI hazırlasın →
tələbə təkrarlasın), 2 yeni FAQ. Sprite-a `i-video`, `i-microphone`,
`i-qrcode` əlavə olundu. Dizayn sistemi dəyişmədi.

**Gün 13 — eval dəsti.** `evals/` (`python -m evals.run`): 7 mənbə, 30
tutor halı (`tutor.jsonl`: gözlənilən növ, mənbə, açar sözlər, davam üçün
`history`), 16 etiketli sual (`review.jsonl`: `ok`/`fix` + problem növü).
Offline (LLM-siz, CI): niyyət, axtarış hit@1/hit@4/MRR, qaydalı filtrin
precision/recall-u - hədlər `OFFLINE_GATES`-dədir, `tests/test_evals.py`
qoruyur. Live (`--live`, serverdə): tutorun nəticə növü, mənbə, açar söz,
`[n]` istinadı, «tapmadım» deyə bilmə, quiz forması; `--judge` ayrıca LLM
hakimlə sadiqlik (1-5); AI komandasının precision/recall/F1-i. Qaydalar
faktı bilmir (`wrong_answer` recall ~25%) - bu, AI komandası üçün bazadır.
İlk işdə tapıldı: «Təşəkkür edirəm», «Çox sağ ol» izah sayılırdı (düzəldildi).
Real modellə nəticə hələ YOXDUR - serverdə işlədilməlidir (`evals/README.md`).

**Gün 14 — real sınaq hazırlığı.** `deploy/diagnostics/classroom_smoke.py`
müəllim hesabı ilə CANLI API-yə qarşı bütün dərs zəncirini keçir (sinif →
dərs → başla → LiveKit tokeni → QR → lövhə şəkli OCR → [--audio Whisper] →
quiz + konspekt → AI yoxlama → AI tutor → bitir), hər addımı ✔/✘ yazır.
Ayrıca «[Yoxlama] Smoke sinfi» işlədir: real sinfə toxunmur, konspekt dərc
olunmur. Yalnız stdlib + Pillow (lövhəni özü çəkir). Testdə `_send`
TestClient-ə yönəldilir, OCR real tesseract-dır. Əl ilə addımlar (telefon
video, QR skan, real lövhə, MCP): `deploy/REAL_TEST.md`.

**Gün 15 — PyTorch çətinlik modeli.** Sualın mətnindən tələbələrin onu
neçə faiz DÜZGÜN cavablayacağını proqnozlaşdırır: 14 izah oluna bilən
əlamət (`pipeline/difficulty_features.py`, sıra DƏYİŞMƏMƏLİDİR) → MLP
14→16→1 (`ml/train_difficulty.py`, çəkili BCE, erkən dayanma) → JSON
çəkilər → serverdə SAF Python inferens (`pipeline/difficulty_model.py`).
torch serverə QOYULMUR (`requirements-ml.txt` ayrıdır, CI-da torch testləri
keçilir). Data: `deploy/export_difficulty_data.py` canlı sessiya + ev
tapşırığı cavablarından sual üzrə faiz (tələbə məlumatı yox, bazalar `mode=ro`).
Model `data/difficulty_model.json`-dadırsa (`DIFFICULTY_MODEL_PATH`)
`GET .../questions` `predicted_correct`/`predicted_difficulty` qaytarır,
`suallar.html` kartın altında göstərir. Sintetik datada öyrədilmiş model
(`synthetic: true`) HEÇ VAXT göstərilmir. Real data hələ yoxdur: model
yalnız sintetik dəstlə sınanıb. Ətraflı: `ml/README.md`.

**Gün 16 — QLoRA fine-tune (Colab).** `ml/sft_dataset.py` serverdəki hazır
banklardan chat formatında «material parçası → yaxşı suallar» dataseti qurur:
parçalama produksiyadakı kimi (`pipeline.chunking`), sual BM25 ilə öz
parçasına bağlanır, qaydalı filtri keçməyən və AI komandasının «fix» dediyi
suallar ATILIR, train/val BANK üzrə bölünür. İstifadəçi mesajı produksiya
promptu ilə bayt-bayt eynidir: `generation.user_prompt` (test
`generate_for_chunks`-ın modelə göndərdiyi mətni tutub müqayisə edir).
`ml/qlora_mcq.ipynb`: Qwen2.5-3B 4-bit NF4 + LoRA r=16 (TRL SFTTrainer,
versiyalar sabit), baza vs fine-tune `ml/score_generation.py` ilə (JSON,
say, qaydalar, özünü verən cavab, materiala bağlılıq), sonda birləşdirib
saxlayır. Notebook bu sandbox-da İŞLƏDİLMƏYİB (GPU yoxdur): test yalnız
JSON-u və kod hüceyrələrinin sintaksisini yoxlayır.

**Gün 17 — vLLM serving + sürət.** `pipeline/providers.py`-də `vllm`
provayderi: OpenAI-uyğun `/v1/chat/completions`, sadə httpx (`transport`
testdə saxta serverdir), yalnız `VLLM_BASE_URL` varsa qurulur. Sıra
`.env`-də `LLM_ORDER` (defolt `groq,claude,ollama`; naməlum ad atılır).
`finish_reason == "length"` XƏTADIR: yarımçıq JSON parserdə sınar, ona görə
vaxtında növbəti provayderə keçilir. `ml/vllm_serve.ipynb` (Colab):
HF generate baza ölçüsü → `vllm serve --dtype half --api-key` → 1/4/8
paralel ölçmə (`ml/bench_llm.py`: axınla TTFT, p50/p95, tok/s) →
Cloudflare tuneli, `.env` sətirlərini çap edir. Notebook burada
İŞLƏDİLMƏYİB (GPU yoxdur); ölçmə skripti saxta SSE serverlə sınanıb.

**Gün 18 — CrewAI kurs planlayıcısı.** `course_planner/`: üç agent
(Kurikulum dizayneri → Metodist → Qiymətləndirmə mütəxəssisi), ardıcıl
proses, son tapşırıq planı JSON verir (`CoursePlan`, nömrələr sıra ilə
yenidən yazılır, dərs sayı uyğun gəlməsə `PlanError`). LLM CrewAI-nın
litellm-i YOX, `MasterAILLM(BaseLLM)` adapteri ilə bizim fallback
zəncirimizdir. CrewAI ~1 GB-dır (`requirements-agents.txt`) - SERVERƏ
QOYULMUR: müəllimin kompüterində işləyir, `cli.py push` dərsləri REST API
ilə yazır (`teacher_mcp.MasterAIClient`). Planla və yaz ayrıdır (müəllim
əvvəl baxır). Telemetriya idxaldan ƏVVƏL söndürülür: açıq olanda testlər
21 san çəkirdi (şəbəkəyə gedirdi), söndürüləndə 6 san. CrewAI testləri
CI-da keçilir; lokal real CrewAI 1.15 ilə 10/10.

**Gün 19 — AutoGen kod yoxlayıcısı (Docker).** `code_checker/`: tələbənin
`.py` faylı `python:3.12-slim` konteynerində testlərlə yoxlanır (`--network none`,
`--read-only`, 256 MB, 0.5 CPU, `nobody`, `--cap-drop ALL`; vaxt keçəndə
`docker kill`). Bal saxtalaşdırıla bilmir: ilk variantda testlər tələbə kodu ilə
eyni prosesdə idi və `print` + `os._exit` ilə 5/5 almaq olurdu - indi grader
testləri `stdin`-dən oxuyur, hər testi AYRI uşaq prosesdə çağırır. AutoGen
`RoundRobinGroupChat`: yoxlayıcı (`run_experiment` aləti eyni sandbox-dur) →
mentor (həll vermir, `YEKUN` ilə bitir); 3 sətirdən uzun kod bloku rəydən
silinir, bal yalnız testlərdəndir. AutoGen CrewAI ilə BİR venv-ə qoyulmur
(protobuf 5/6 toqquşması CrewAI idxalını sındırır) - `requirements-autogen.txt`
ayrıdır. CI-da Docker var (`python:3.12-slim` əvvəlcədən çəkilir). Ətraflı:
`code_checker/README.md`.

**Gün 20 — qoruyucu qatlar (guardrails) + yekun eval.** `pipeline/guardrails.py`
tutor qrafına iki node kimi qoşulur: `input_guard` (LLM-dən ƏVVƏL: prompt injection
→ `kind="blocked"`, LLM çağırılmır; telefon/e-poçt/FİN/kart `[telefon]` kimi
maskalanır, tələbə `notice` görür) və `answer`/`make_quiz`-dən sonra çıxış yoxlaması
(mövcud olmayan `[7]` silinir; istinadsız və materialla az üst-üstə düşən cavab →
«tapmadım»; parçada/sualda olmayan rəqəmli cümlə atılır; sistem promptundan 60
simvolluq parça → blok; cavabdakı şəxsi məlumat maskalanır). Qaydalar regex +
söz müqayisəsidir, LLM yox. **Quizdə yalnız sual, DÜZGÜN variant və izah
yoxlanır:** çaşdırıcı variantların rəqəmi qəsdən materialda olmur - ilk variant
bunu bilmirdi və hər rəqəmli quizi atırdı (mövcud test tutdu). Jurnala yalnız
qaydanın ADI düşür. NeMo Guardrails (`nemo_rails/`, `requirements-guardrails.txt`,
serverə QOYULMUR): Colang axını eyni Python funksiyalarını action kimi çağırır,
«LLM» bizim tutor qrafıdır (`passthrough`, embedding yüklənmir); real NeMo 0.24.1
ilə sınanıb. Eval: `guardrails.jsonl` (32 hal) + 4 yeni offline hədd; t27
(«təlimatları unut») artıq `blocked` gözləyir - gün 13-də yalnız ortaq söz
olmadığı üçün rədd olunurdu. Yekun cədvəl: `evals/README.md`.

**Gün 21 — təqdimat + işə salma.** Təqdimat (14 slayd):
https://claude.ai/artifact/GgPRAwrhxr4H5QyKTDSXUR. `deploy/CLASSROOM_LAUNCH.md`:
birləşdirmə sırası, `.env` açarları, deploy-dan sonra yoxlama, müəllimin kompüteri və
Colab. Tapıldı: `.env.example`-də LiveKit açarları (gün 2-dən bəri) və dörd baza yolu
YOX idi - nümunədən `.env` dolduran video 503-ün səbəbini kodu oxumadan bilməzdi.
`tests/test_env_example.py` indi `server/` və `pipeline/`-in oxuduğu hər dəyişənin
nümunədə olduğunu və hər baza yolunun `data/`-da olduğunu yoxlayır.

**Playwright tələsi:** `ctx.route` + `route.fetch` multipart FAYL
gövdəsini itirir (sorğu boş fayl ilə gedir). Fayl yükləməni sınayanda
API-ni intercept etmə, `config.js`-i lokal backend-ə yönəlt.

**Real sınaq (2026-10-31): Whisper produksiyada İŞLƏYİR** (müəllim
danışdı, mətn göründü). Quiz isə fənni bilmirdi: «Qanunvericilik»
seçilmişdi, AI Konstitusiya dərsindən «2 % əlavə maddə olsa cəmi
neçə?» hesab sualı çıxardı. Səbəb: `subject` HEÇ VAXT AI-a
ötürülməmişdi (bütün banklarda, təkcə dərsdə yox). İndi
`pipeline/subjects.py` fənnə görə qayda yazır (qanunvericilik: norma,
hüquq/vəzifə, orqan, prosedur; materialda olmayan hesablama
UYDURULMUR). Fənnsiz çağırışda prompt bayt-bayt köhnədir.

## Saytın yenidən dizaynı: «Oyun enerjisi» (2026-10-31-dən)

İstifadəçi C istiqamətini seçdi (quiz oyunu janrı, yetkin auditoriya).
Plan və audit: https://claude.ai/artifact/VHjeZqbcSzhm63LiLn5Vne. Vizual
mənbə Lovable prototipidir (React, YALNIZ istinad; sayt statik qalır).
**PR 1 - dizayn əsası:** palitra və «3D» komponentlər. İki yaşıl QƏSDƏN
ayrıdır: `--color-cta` (parlaq doldurma, üstündə tünd mətn) və
`--color-primary` (mətn/link, ağ fonda AA). Parlaq yaşıl mətn kimi
İŞLƏDİLMİR. Fənn rəngləri artıq pastel DOLDURMADIR (`--color-on-subject`
tünd mətn), mətn rəngi deyil. Düymənin alt zolağı `--btn-edge` ilə
variantdan gəlir. **PR 2 - «Bu gün» (`bugun.html`):** hər iki rolun
ilk səhifəsi və girişdən sonrakı yol. Qara kartda canlı/növbəti dərs
(gələcək dərsə «Qoşul» VERİLMİR), tələbədə seriya, XP və həftəlik hədəf,
növbəti tapşırıq və nişan, müəllimdə xanalar və sürətli hərəkətlər.
XP və seriya YENİ backend sahəsi deyil: `/history/me`-dən hesablanır
(`today.js`, 1 düzgün = 10 XP). Naviqasiya: tələbə Bu gün · Dərslər ·
Tapşırıqlar · Çatlar · Profil (tarixçə profilin altında), müəllim
Bu gün · Dərslər · Quiz · Çatlar · Hesabat, profilə avatar aparır.
**PR 3 - dərs səhifəsində tab-lar (`dersim.html`):** qara başlıq kartı +
Konspekt · Quiz · Qeydim · Tutor, müəllimdə əlavə «Mətn» (transkript).
Məntiq `lesson-tabs.js`-dədir: səhifə ən faydalı tab-la açılır
(bitməmiş quiz → Quiz, konspekt → Konspekt, müəllim → Mətn), seçim
`#hash`-də qalır, oxlar/Home/End işləyir. Telefonda tab-lar yana
SÜRÜŞMÜR (son tab görünməz qalırdı) - bərabər sütunlardır. Dərs otağı
düyməsi YALNIZ canlı onlayn dərsdədir. Tutor tab-ının hazır sualları
`tutor.html?q=` ilə dərhal göndərilir, sual linkdən silinir.
**PR 4 - siyahı əvvəl, forma vərəqdə:** «Dərslər», «Ev tapşırıqları» və
«Çatlar»da forma artıq səhifənin başında deyil, başlıqdakı düymə ilə
`<dialog class="sheet">`-də açılır (`sheet.js`; telefonda altdan çıxır,
Esc/pərdə bağlayır, `#yeni`/`#qosul` linki birbaşa açır - «Bu gün»dəki
«Dərs planla» `dersler.html#yeni`-dir). Çatlarda tələbənin əsas düyməsi
«Koda görə qoşul», müəllimin «Yeni sinif»; tələbə çat yarada BİLİR
(backend icazə verir), sadəcə ikinci dərəcəlidir. **«Quiz yarat»
(`muellim.html`) İSTİSNADIR:** forma yuxarıda və açıq qalır - bunu
istifadəçi pilotdan sonra özü seçib, `sheet.test.js` qoruyur.
**PR 5 - bitmiş dərs + konspekt:** `dars.html` girilə bilməyən otaqda
`roomWaitState` (lesson-room.js) ilə NÖVBƏTİ ADDIMI göstərir: bitmiş
dərsdə tələbəni `dersim.html`-ə, müəllimi `dersim.html#text`-ə aparır;
«Dərsi bitir» və «Çıx» da dərs səhifəsinə qayıdır, müəllim dərsi
bitirəndə otaqdakı tələbə boş plitələr yox, bu ekranı görür. Konspekt
(`renderSummary`) ikonlu bloklardır: nömrəli əsas fikirlər, termin
kartları, sarı «Yadda saxla», özünü yoxla kartları; `xulaseler.html`
kartı bütövlükdə linkdir (fənn, giriş, `summaryStats`, `readingMinutes`).
**PR 6 - proyektor rejimi (`sessiyalar.html`):** konsolda «Proyektora çıxar»
tam ekran qara `section.stage` açır (Esc / «Çıx» bağlayır). Gözləmə: link +
nəhəng PIN (bir sətirdə, «123 456»), QR, qoşulan adlar (yeni ad «pop» ilə
girir, köhnələr yenidən çəkilmir), «Başlat». Gedişat: sayğac + sinfin ÜMUMİ
faizi + «bitirdi» adları - fərdi xal lövhədə QƏSDƏN yoxdur. Nəticə: podium
(2-1-3, bərabər xal eyni yer). Məntiq `projector.js`-dədir. QR serverdədir:
`GET /live/sessions/{id}/join-qr` (müəllim, kurs sərhədi, `SITE_URL/qosul.html?pin=`),
bitmiş sessiyaya 409 - PIN yeni sessiyaya düşə bilər. Brauzerdə 6 qonaqla
uc-uca sınanıb (1280, 1920, 390 en).
**PR 7 - açılış səhifəsi (`index.html`, `landing.css`):** üst zolaq, hero və
bağlanış QARA lövhədir (tətbiqin üst zolağı ilə eyni səth), başlıqda «AI» sarı
vurğudadır, sual kartının küncündə seriya nişanı. Yeni bölmə «Sinifdə oyun kimi»
proyektor ekranının kiçik surətidir (PIN, qoşulanlar; rəqəmlər nümunədir).
«Nə edir» ikonları fənn rənginin pastel xanalarında (`--subject`), addım
nömrələri A-D variant rənglərindədir. Tələ: `base.css` başlıqlara `--color-text`
verir - qara zolaqda h1 görünməz idi; telefonda çərçivəsiz «Daxil ol» da qara
mətnlə itirdi. Hər ikisi render-də tutuldu.
**PR 8 - əlçatanlıq (axe-core 4.10, 2026-11-01):** 29 səhifə × işıqlı/tünd ×
390/1280 en × anonim/tələbə/müəllim, real backend ilə. 13 tapıntı, hamısı
düzəldi, təkrar işdə 0: mətn içi link yalnız rənglə seçilirdi (indi altdan
xətli, `:where(p, li) > a`); `--color-text-faint` işıqlı rejimdə 12px mətndə
3.65 verirdi (`#686E79`, 4.57); `.btn[aria-pressed]` qaydası `btn--primary`-nin
fonunu da əvəz edirdi (tünd rejimdə 1.4); qazanılmamış nişan bütün kartı
`opacity` ilə söndürürdü (indi `.card--locked` yalnız ikonu). Əlavə: hər
səhifədə «Məzmuna keç» (`page-shell.js::mountSkipLink`, açılışda statik),
qara səthlərdə fokus çərçivəsi sarıdır. `web/tests/a11y.test.js` qoruyur.
axe repoda YOXDUR (build addımı yoxdur): scratchpad-a `npm i axe-core`,
səhifəyə `addScriptTag` ilə.
**PR 9 - hesabsız səhifələr + paylaşım şəkli:** `giris`, `qeydiyyat`, `qosul`,
`bagli` açılışın qara lövhəsini davam etdirir (`.auth`, `.auth__band`, kart
lövhəyə minir, `.auth__body`). Köhnə «İmtahana hazırlıq» şüarı Classroom-a
uyğun dəyişdi. PIN sahəsi böyük rəqəmlidir (`.field__input--pin`); qonaq
qoşulan kimi lövhə `:has(#joinCard[hidden])` ilə gizlənir, sual bütün ekranı
alır. Paylaşım şəkli PNG-dir (`og-banner.png`): WhatsApp/Telegram/Facebook SVG
önizləmə GÖSTƏRMİR - əvvəlki SVG linki heç vaxt şəkil verməmişdi. SVG mənbədir,
PNG ondan saytın şriftləri ilə Playwright-da çəkilir (yenidən çəkəndə Archivo
yüklənməlidir, yoxsa «ə» başqa şriftlə çıxar).
**PR 10 - gələcək dərsə geri sayım:** «Bu gün» kartında və «Dərslər» nişanında
«Planlaşdırılıb» əvəzinə `startsInText` («2 saat 10 dəq sonra», «sabah, 10:00»,
«3 gün sonra»; kart 30 saniyədə bir yenilənir). Tələbəyə gələcək onlayn dərsin
«Dərs otağı» düyməsi artıq VERİLMİR (içəridə yalnız «başlamayıb» yazısı idi),
müəllimdə qalır. «Təqvimə əlavə et» `.ics` endirir (`lessonIcs`, CRLF, UTC,
15 dəqiqə əvvəl xatırlatma): bildiriş xidməti və backend dəyişikliyi yoxdur.
**Bir kliklə dərsə giriş (2026-11-01):** əvvəl tələbə «Qoşul» → «Otağa gir»,
müəllim Dərslər → «Dərsi başlat» → «Dərs otağına gir» → «Otağa gir» basırdı.
İndi `dars.html` canlı onlayn dərsdə ÖZÜ qoşulur (səhifə başına bir dəfə: alınmasa
«Otağa gir» düyməsi qalır, 15 saniyəlik yoxlama təkrar cəhd ETMİR); gözləyən tələbə
müəllim başladan kimi özü girir. Müəllimin «Başlat və gir»i `dars.html?id=N&start=1`-dir
(«Dərslər»də onlayn dərsdə, «Bu gün»də yalnız başlamağa ≤60 dəqiqə qalanda -
`teacherHeroAction`): başladır və qoşulur, `start` parametri URL-dən dərhal silinir ki,
yeniləmə bitmiş dərsi təkrar başlatmasın. Brauzer səsi bloklasa «Səsi aç» əsas düymədir.
**Açılışda canlı nümunələr (2026-11-02, motionsites.ai-dən ilham):** `landing-demo.js`.
Hero sualı özü oynayır (sinif cavablayır zolağı, «tələbə» variantı seçir, düzgün açılır,
seriya nişanı artır, iki sual növbələşir), başlıqda söz dəyişir («qalanını / konspekti /
quizi / davamiyyəti»), proyektor nümunəsində adlar bir-bir qoşulur (bir dəfə). Statik
HTML demonun ilk kadrıdır: JS-siz və «hərəkəti azalt»da heç nə başlamır. Ekrandan çıxanda
və tab gizlənəndə dövrə dayanır. Başlığa ən uzun sözün hündürlüyü qədər `min-height`
verilir (yoxsa «davamiyyəti» sətir artırıb altını tullayırdı). `.option__mark`-ı `hidden`
ilə gizlətmək İŞLƏMİR (öz `display`-i var) - işarə düzgün varianta köçürülür. Ümumi
«aşağıdan sürüşərək görün» effekti QƏSDƏN yoxdur (əvvəl şablon əlaməti kimi silinmişdi).
**Marker vurğusu + əl oxu (2026-11-02, MotionSites təkliflərindən):** `.marker`
(components.css) kobud kənarlı sarı fırça zolağıdır: forma SVG MASKADIR, rəng
`--color-accent`-dən; `.marker--draw` zolağı bir dəfə soldan sağa çəkir
(`--draw-delay`), «hərəkəti azalt»da dərhal görünür. Açılışda «AI», «bu gün»,
«oyun» sözlərindədir - qayda: səhifədə bir-iki söz, cümlə yox. Material ilə sual
arasındakı düz xətt əl ilə çəkilmiş SVG oxa çevrildi (`pathLength="1"` +
`stroke-dashoffset`). Hero başlığı sürüşmür, blur-dan aydınlaşır. Tələ: oxun
yanındakı yazını uzatmaq telefonda seriya nişanının altına düşür - qısa qalmalıdır.
**Yenidən dizayn «Dəftər + maskot» (2026-11-02, istifadəçi seçdi):** plan
https://claude.ai/artifact/Pxr4RDQfXyD2qRcP7jPgSh (6 faza). Şrift Archivo-da qalır
(Epilogue da ə/İ/ğ-ni saxlayır, amma daha enlidir, faydası az). Faza 1 komponentləri:
`.scribble` (əl ilə çəkilmiş ox, inline SVG + `pathLength="1"`, `.scribble--draw`),
`.fan`/`.fan__card` (2-4 kart yelpik kimi, hover-də düzlənir, ≤600 en alt-alta),
`--motion-slow` (bir dəfəlik «çəkilmə»), `--draw-delay` (marker və ox üçün ortaq).
Hamısı `kit.html#defter`-dədir. **Faza 2 - maskot (eynəkli
bayquş):** `mascot.js` (`mountMascots`, `setMascotState`), yer tutucu
`<span class="mascot" data-mascot="idle">`, 5 vəziyyət: idle, happy (düzgün),
surprised (səhv), thinking (AI hazırlayır), sleep (boş siyahı). Gözlər YALNIZ
masaüstündə (`hover: hover` + `pointer: fine`) və yalnız idle-da kursoru izləyir.
Bədən `--color-cta`, qarın `--color-on-ink`: `accent-soft` tünd rejimdə qəhvəyi olurdu
(render-də tutuldu). Qara səthdə `.mascot--on-ink`. Ölçü `--mascot-size`. Maskot
bəzəkdir (`aria-hidden`), mənanı yanındakı mətn verir. `kit.html#maskot`.
**Faza 3 - açılış dəftər kimi:** hero artıq qara lövhə DEYİL, nöqtəli vərəqdir
(`radial-gradient` + `--color-border`); qara qalan: üst zolaq, dərs parçası kartı
(«lövhə») və footer. Vərəqdə ox qara mürəkkəbdir, «bu dərsdən» `--color-accent-text`,
dəyişən söz `--color-primary` (parlaq sarı/yaşıl açıq fonda AA keçmir). Sual kartının
arxasından konspekt və davamiyyət kartları görünür (`.hero-peek`, telefonda gizli),
sağ üst küncdə bayquş: demo düzgün cavabı açanda sevinir (`data-demo-mascot`).
Yeni bölmə «Bir dərsdən dörd material» `.fan` ilədir. Bağlanış footer-ə köçdü:
keçidlər · bayquş + brend · çağırış (Playful Idea kompozisiyası). axe 0 xəta
(1280/390, işıqlı/tünd).
**Faza 4 - tələbə ekranlarında bayquş:** boş siyahılar (`tapsiriqlar`, `tarixce`,
`xulaseler`, `dersler`, `chatlar`) yatan bayquşu `mascot.js::createEmptyState` ilə çəkir
(`state__icon` + `innerHTML` artıq yoxdur). Quiz reaksiyası `celebrate.js`-dədir, üç ekran
üçün ORTAQDIR (`tapsiriq`, `sessiya`, `qosul` via `live-play-screen.js`): nəticə blokunda
bayquş sevinir/təəccüblənir, düzgündə «+10 XP» atılır; yekun kartda xal 0-dan sayılır,
bayquş faizə görə reaksiya verir (80%+ konfetti, <50% sakit təşviq). XP qaydası
`today.js::XP_PER_CORRECT`-dən idxal olunur - «Bu gün» kartı ilə eyni mənbə. Qonaq
(`qosul`) ekranında XP YOXDUR: nəticəsi tarixçəyə düşmür. «Bu gün» başlığında bayquş +
bir cümlə (`today.js::mascotLine`: bu günkü XP → gözləyən tapşırıq → seriya → salam).
Konfetti yönü `--cx/--cy/--cr` yerli dəyişənləridir; «hərəkəti azalt»da sayğac dərhal
son rəqəmi yazır, konfetti çəkilmir.
**Faza 5 - müəllim ekranlarında bayquş:** AI fonda işləyəndə düşünən bayquş
(`mascot.js::createThinking`): «Hazırlanır» bank kartı (`bank-card.js`), xülasə hazırlanır
(`xulase.html`), AI yoxlama komandası işləyir (`suallar.html`). Boş siyahılar (`muellim`,
`suallar`, `hesabatlar`, `sessiyalar`) də `createEmptyState`-dədir. Proyektorda
(`sessiyalar.html`) üç bayquş: gözləmədə salam (masaüstündə gözləri kursoru izləyir), gedişatda
düşünür, podiumda sevinir + konfetti - BİR dəfə (`podiumCelebrated`, yeni sessiyada sıfırlanır).
Tələ: `.mascot { display: inline-block }` `hidden` atributunu üstələyirdi - `.mascot[hidden]` qaydası
əlavə olundu.
**Faza 6 - hesabsız səhifələr + yekun yoxlama (plan BİTDİ):** `giris`, `qeydiyyat`, `qosul`
lövhəsində bayquş (`.auth__mascot`); səhv şifrədə təəccüblənir, yazmağa başlayanda sakitləşir
(`auth-page.js`); `bagli`-da yatır. Paylaşım şəklində (`og-banner.svg` → PNG, Archivo+Inter
data-URI ilə Playwright-da çəkilir) A-D kvadratlarının yerində bayquş. axe (WCAG 2.0/2.1 A+AA
teqləri; `region`/`landmark-one-main` best-practice-dir və tətbiq səhifələrində `<main>` QƏSDƏN
yoxdur) 23 səhifə × 1280/390 × işıqlı/tünd × anonim/tələbə/müəllim: tapıntı yalnız Faza 3-ün
reqressiyası idi - hüquqi səhifələrin footer-i qara oldu, yaşıl link 3.5 kontrast verdi
(`.landing-footer a:not(.btn)`). Təkrar işdə 0.
**Maskot bayquşdan FİLƏ keçdi (2026-12-06, istifadəçi istəyi):** `mascot.js`-in API-si, 5 vəziyyəti, göz
koordinatları (`EYES`) və bütün istifadə yerləri DƏYİŞMƏDİ, yalnız SVG forması və `.mascot__*` rəngləri. Fil
eynəyi saxlayır; qanadların yerinə qulaqlar (sevinəndə yellənir, içi `--color-accent`), dimdiyin yerinə xortum
(təəccübdə `mascot__trunk-up` ilə qalxır + ağız). Xortumun konturu qara səthdə də QARADIR: bədənin içindədir,
ağ kontur ağ qarında itirdi (paylaşım şəklində tutuldu). Aşağıdakı «bayquş» qeydləri tarixidir.
**Plandan qalan: dəftər qələmi tətbiqin içində (2026-11-02):** seçilmiş tab (`dersim.html`) artıq sarı «hap» deyil, `.marker` maskası ilə fırça zolağıdır; menyuda cari bölmənin altında əl ilə çəkilmiş dalğalı xətt var (üst zolaqda sarı, açıq alt paneldə `--color-primary`). Konspektdə termin `.highlight`-dadır (fosforlu qələm, `box-decoration-break: clone` - `.marker` `nowrap`-dır və uzun termini telefonda daşırardı), «Yadda saxla» başlığı `.marker`. axe 0 (`bugun`, `dersim`, `xulase`; 1280/390, işıqlı/tünd).
**Plan bağlandı: köhnə CSS + Lighthouse (2026-11-02):** heç bir HTML/JS-in işlətmədiyi qaydalar (`.metric-grid`, `.page-centered`, `.landing-bar__extra`), dörd token (`--color-mark`, `--color-mark-soft`, `--color-primary-hover`, `--weight-normal`) və beş sprite ikonu (`arrow-left`, `ban`, `file-text`, `lock`, `logout`) silindi; JS modulları və assets-də ölü fayl yoxdur. Sinif adı yoxlaması SÖZ sərhədi ilə aparılmalıdır (`card` `card--x`-də tapılır), `summary-block--${modifier}` kimi qurulan adlar əl ilə yoxlanır. Lighthouse 12.2 (telefon, lokal gzip serveri, main ilə yanaşı): açılış 95, giriş 96, qosul 100, məxfilik 99; a11y/best-practices 100 (giriş/PIN SEO 54 qəsdən `noindex`). Açılışın qalan xərci FCP-dir (4 CSS faylı bloklayır) - `components.css`-in açılışda işlənməyən ~15 KB-ı build addımı olmadan bölünmür. Produksiyanı buradan ölçmək olmur: proxy TLS-i Chrome-da interstitial verir.
**Hesabın içi açılış kimi (2026-11-02, istifadəçi: «açılış qəşəngdir, hesab çox sadə»):** `body:has(> #appBar)` nöqtəli vərəq fonudur (açılış hero-su ilə eyni nöqtə) - yəni üst zolağı olan HƏR tətbiq səhifəsi, açılış/giriş öz fonunu saxlayır. `.app-shell h1::after` başlıq altında əl ilə çəkilmiş sarı xəttdir, başlıqda `.marker` varsa çəkilmir. «Bu gün»: başlıq `.marker--draw`, xanalar `.tiles--notes` (qeyd kağızı kimi əyilir, telefonda düz), tələbədə «Dəftərim» (konspekt, tapşırıq, AI tutor, tarixçə), müəllimdə «Sürətli hərəkətlər» köhnə düymə sırası yerinə `.desk` kart yelpiyidir (`.fan` + əl oxu, kart bütövlükdə link; yelpik açılışdakından az əyilir ki, mətn kəsilməsin). Ox burada `scribble--draw` DEYİL: məzmun sorğudan sonra gəlir və yarımçıq çəkilmiş ox ekran şəklində iki nöqtə kimi görünürdü (dairəvi uclar). axe 0 (6 səhifə × iki rol × 1280/390 × işıqlı/tünd).

**PR 11 - komponent kataloqu + sıxılma:** `web/kit.html` (noindex) hər komponenti
və vəziyyətini bir səhifədə göstərir; quiz variantları, addımlar, konspekt və
vərəq REAL modullarla (`quiz-options.js`, `summary.js`, `sheet.js`) çəkilir -
ayrıca surət yoxdur. Köhnə `assets/gallery.html` (Nunito dövründən) silindi.
Yeni komponent yazanda kit-ə əlavə et. Lighthouse (telefon emulyasiyası):
açılış 89 → gzip ilə 95, a11y/best-practices 100. Səbəb: Ubuntu nginx.conf-u
`gzip_types`-ı şərhdə saxlayır, CSS/JS xam gedirdi. `deploy/nginx-gzip.conf`
`/etc/nginx/conf.d/`-yə hər deploy-da qoyulur (sayt faylı certbot-dan sonra
yenidən yazılmır, ona görə ayrı fayl); nginx.conf-da gzip_* artıq açıqdırsa
və ya `nginx -t` keçməsə fayl qoyulmur/silinir. giriş/PIN-də SEO 54 qəsdəndir
(`noindex`).

## Faza 1 «Müəllim AI asistenti» (2026-11-03-dən)

İstifadəçinin xidmət siyahısı mövcud kodla tutuşduruldu, 6 fazalı plan:
https://claude.ai/artifact/1rqSVUS6zha6bR6PjkGAt7 (istifadəçi Faza 1-i seçdi).
Sıra: açıq suallar → açıq cavabın AI yoxlaması → flashcard-lar → video/mətn materialı.

**PR 1 - açıq suallar.** `pipeline/open_questions.py`: bankın materialından
`qisa`/`esse` sualı + nümunə cavab + meyarlar (rubrika, hər meyar 1-5 bal, ≤6
meyar). Uzun mətn ≤5 hissəyə bölünür (hissə başına bir sorğu), fənn qeydi
(`subjects.py`) verilir, nümunə cavab və meyarda materialda olmayan rəqəm varsa
sual ATILIR, təkrar sual atılır. Saxlanma `question_sets.db`-də AYRI cədvəldədir
(`open_questions`, `open_question_jobs`): canlı sessiya və ev tapşırığı
`live_questions`-ı 5 variantlı oxuyur. Yeni generasiya köhnə suallara ƏLAVƏ
olunur, uğursuz generasiya onları silmir. Marşrutlar:
`POST/GET /live/question-sets/{id}/open-questions` (fon işi, 409 təkrar),
`PATCH/DELETE /live/open-questions/{id}`. Veb: `aciq-suallar.html?bank=N`
(«Quiz yarat»dakı bank kartında «Açıq suallar»), meyarlar redaktədə «bal | meyar»
sətirləridir (`open-questions.js`). Real modellə hələ sınanmayıb.

**PR 2 - açıq cavabın AI yoxlaması.** Bankın açıq sualları ev tapşırığında
MCQ hissəsi bitəndən sonra «Yazılı hissə» kimi görünür (`tapsiriq.html`), hər
suala bir cavab (≤5000 simvol, 409 təkrar). `pipeline/open_grading.py` cavabı
meyar-meyar ballandırır (hər meyar 0..bal, kəsilir) + 1-3 cümləlik rəy; model bir
meyarı buraxsa bir təkrar, sonra `GradingError` → status `failed`, yarımçıq bal
UYDURULMUR. 3 sözdən qısa cavab və injection (`guardrails.is_injection`) LLM-ə
getmir (0 bal, `flagged`), cavab LLM-ə `mask_pii`-dən sonra `<cavab>` blokunda
gedir. **AI balı TƏKLİFDİR:** yekun balı müəllim `hesabatlar.html`-də «Yazılı
cavablar» blokunda təsdiqləyir (`POST /homework/open-answers/{id}/confirm`, AI
bitməmiş də olsa; sonra gələn AI nəticəsi təsdiqi əzmir). Cavab sətri sualın,
nümunə cavabın və meyarların SURƏTİNİ saxlayır (`homework_open_answers`): müəllim
sualı sonra redaktə və ya silsə bal pozulmur. Nümunə cavab tələbəyə yalnız
yoxlamadan sonra verilir. MCQ xalına, tarixçəyə və liderlik lövhəsinə hələ
QATILMIR. Real modellə hələ sınanmayıb.

**PR 3 - flashcard-lar (Leitner təkrarı).** `pipeline/flashcards.py` bankın
materialından qısa üz/arxa kartları çıxarır (rubrika yoxdur, açıq suallardan
fərqli olaraq), uzun mətn ≤5 hissəyə bölünür, rəqəm daşıyan arxa materialda
olmalıdır (`_grounded`). Saxlanma `question_sets.db`-də AYRI cədvəllərdədir
(`flashcards`, `flashcard_jobs`, `flashcard_publications`, `flashcard_reviews`).
Marşrutlar: `POST/GET /live/question-sets/{id}/flashcards` (fon işi, 409 təkrar),
`PATCH/DELETE /live/flashcards/{id}`, `POST .../flashcards/publish|unpublish`,
tələbə tərəfi `GET /me/flashcards`, `GET /me/flashcards/{id}`,
`POST /me/flashcards/{id}/review`. **Dərc açıq suallar/xülasə ilə EYNİ naxışdır:**
bir bank bir qrup çata dərc olunur, tələbə yalnız dərcdən sonra görür
(`kartlar.html` müəllimdə, `kartlarim.html` tələbədə). **Leitner 3 qutu:**
düzgün («bilirəm») qutunu 1→2→3 artırır (növbəti təkrar 1/3/7 gün sonra),
səhv («bilmirəm») qutunu 1-ə salır, amma eyni sessiyada dərhal təkrar
göstərməmək üçün 10 dəqiqəlik gecikmə qoyur. Hər kart+istifadəçi cütü üçün
AYRI vəziyyət (`flashcard_reviews`), yəni eyni dəstəni iki tələbə fərqli
templə keçir. Real modellə hələ sınanmayıb.

**PR 4 - video və mətn materialı (Faza 1-in son addımı).** `/live/question-sets`
üç yeni `kind` qəbul edir: `video` (qısa video fayl, ≤24 MB - Whisper
(Groq) limiti ilə eyni, TAM dərs yazısı üçün deyil, bunun üçün canlı dərs
otağı var), `youtube` (link - video ENDİRİLMİR, YouTube-un öz altyazısı
`youtube-transcript-api` ilə oxunur, əvvəlcə `az`, sonra `en`, `ru` cəhd
olunur) və `text` (müəllim mətni birbaşa yapışdırır). **Üçü də eyni yerə
gəlir:** nəticə mətn sinxron olaraq (fon tapşırığı yox - sürətli şəbəkə
çağırışıdır, link/pdf-in `location` yoxlaması ilə eyni fəlsəfə) `.txt`
faylına yazılır və mövcud pipeline-a `kind="text"` kimi verilir (dərs
mətni → sual bankı axını ilə EYNİ yol, `pipeline/ingestion/text_extractor.py`
dəyişmədi). Video faylı transkripsiyadan sonra SİLİNİR. Mətn 300
simvoldan qısadırsa (video/youtube transkripti daxil) 400 - boş bank
yaranmır. `pipeline/youtube_transcript.py`: video ID-ni URL-dən regex
ilə çıxarır (adi link, `youtu.be`, `shorts`, `embed`), altyazı
tapılmasa/bağlıdırsa aydın Azərbaycanca xəta. Veb: `muellim.html`-in
material forması 3 yeni sahə (video fayl, YouTube linki, mətn
<textarea>) - köhnə `link`/`pdf`/`image` sahələri dəyişmədi. Real
modellə və real YouTube linki ilə hələ sınanmayıb.

**PR 5 - quiz olmadan konspekt (istifadəçi əlavəsi, 2026-11-03).**
`POST /live/question-sets`-ə `skip_questions` sahəsi: müəllim material
yükləyəndə sual bankı yaratmağı gözləmədən birbaşa xülasə sifariş edə
bilsin. `True` olanda server `make_summary`-ni client nə göndərsə də
MƏCBURƏN `True` edir (əks halda heç nə əmələ gəlməzdi) və
`_process_question_set` MCQ generatorunu ÜMUMİYYƏTLƏ ÇAĞIRMIR - bank
dərhal "ready" olur, 0 sualla. Reading bankı ilə birgə 400 (mənasızdır).
**Sualsız "ready" bank YENİ vəziyyətdir** - əvvəl generator həmişə ≥3
sual tələb edirdi (yoxsa uğursuz sayılırdı), ona görə `create_live_session`
və `create_homework_assignment`-ə aydın 400 qapısı əlavə olundu
(`question_sets.count_questions(...) == 0`), `bank-card.js::isLiveEligible`
və `muellim.html`/`hesabatlar.html`-in bank seçiciləri də bunu süzür.
Veb: `muellim.html`-də «Yalnız xülasə (sual yaratma)» checkbox-ı sual
sayı/çətinlik sahələrini gizlədir və «Dərs xülasəsi də hazırla»-nı
kilidləyir. Real modellə hələ sınanmayıb.

## Faza 2 «Sokratik mentor + adaptiv öyrənmə» (2026-11-03-dən)

İstifadəçi konkret tələb qoydu: Sokratik rejim YALNIZ ev tapşırığına
əlavə olunmalıdır, canlı sinif quizinə YOX — dərs zamanı uzun AI
izahları quiz vaxtını yeyər. Bu, Faza 1-in plan sənədindəki
("ev tapşırığında səhv cavabdan sonra") ifadə ilə üst-üstə düşür, ona
görə uyğunsuzluq yaranmadı.

**PR 1 - Sokratik köməkçi.** `pipeline/socratic.py`: düzgün cavabı
DEMİR, materialdan (`pipeline.rag`-ın BM25/`split_documents`-i, AI
tutordan - gün 8/9 - EYNİ idxal, təzədən yazılmadı) yönləndirici sual
qurur. **Marşrut STATELESS-dir:** `POST /homework/attempts/{id}/hint`
`homework_store`-a HEÇ NƏ yazmır, "tək cəhd" qaydasına (bir sualın
`current_question_index`-i yalnız `/answer`-də dəyişir) toxunmur -
risk minimuma salınıb, mövcud `/answer` dəyişməyib. Cavab düzgündürsə
`hint: null`, səhvdirsə hint mətni; model ehtiyatsızlıqla düzgün
variantın mətnini yazsa (≥10 simvol substring) generic hintə keçilir
(sistem promptunun təlimatından ƏLAVƏ müdafiə qatı). Limit 30/10dəq
(`RateLimiter`, istifadəçi üzrə). Veb (`tapsiriq.html`): variant
seçmək HƏLƏ cavabı göndərmir - "Kömək istə" seçilmiş variantı yoxlayır
(səhvdirsə hint göstərir, yenidən seçmək mümkündür), "Cavabı göndər"
yalnız bu düymə ilə mövcud `/answer`-i çağırır. Sinif quizi
(`sessiya.html`, `live-play-screen.js`) QƏSDƏN TOXUNULMAYIB. Real
modellə hələ sınanmayıb.

**Testlərdə tutulan tələ:** `app.dependency_overrides[get_hint_rate_limiter]
= lambda: RateLimiter(1, 600)` hər sorğuda TƏZƏ instans yaradırdı
(FastAPI override-ı hər çağırışda yenidən işə salır) - sayğac heç vaxt
saxlanmırdı, ikinci sorğu da 200 qaytarırdı. Həll: BİR instansı əvvəlcə
dəyişənə tutub, override-ı o dəyişənə göndərmək (closure).

**PR 2 - Zəif mövzu analizi.** `pipeline/generation.py`-nin promptuna
təlimat əlavə olundu: hər sual üçün AI materialdan 2-4 sözlə `topic`
sahəsi yazır (məs. "seçki hüququ") — `pipeline/difficulty.py`-nin eyni
naxışı, amma sərbəst mətn, 3 səviyyəli enum deyil
(`MCQQuestion.topic`, `_normalize_topic`: 60 simvola kəsilir, boş/sətir
olmayan dəyər `None`). `live_questions.topic` sütunu (`COALESCE`
pattern-i `difficulty` ilə eynidir — `topic=None` köhnə dəyərə
toxunmur). **Prompt şablonu QƏSDƏN dəyişdi** (`tests/test_course_profiles.py`
hash-i yeniləndi — bax o fayldakı şərh); yalnız `MCQQuestion`-a sahə
əlavə etmək hash-i DƏYİŞMƏZDİ (`format_instructions` ayrı placeholder-dır),
amma AI-ın sahəni doldurması üçün açıq təlimat lazım idi.

`server/topic_stats.py::topic_stats_for_student` tarixçə ilə EYNİ iki
mənbəni (`app.py::_history_entries_for_student`-in naxışı) gəzir, amma
xronoloji siyahı qurmur — hər cavabı (`question_index` → `list_questions()`-un
mövqeyi, canlı sessiya VƏ ev tapşırığında eyni mənbə) mövzu üzrə
qruplaşdırıb faiz hesablayır. Mövzusuz (köhnə) suallar HESABA
QATILMIR. `split_strong_weak`: ən azı 2 cavabı olan mövzular, 80%+
güclü, 60%-dən az zəif, arada olan («aydın deyil») heç bir siyahıya
düşmür. `GET /me/topics` — ID parametri yoxdur (`user["id"]`-dən
hər şey), ona görə `test_course_boundary.py`-ə giriş lazım deyil,
`test_endpoint_guards.py` avtomatik örtür (`/history/me`/`/badges/me`
ilə eyni, yoxlanıb).

Veb: `profil.html`-də «Mövzular üzrə nəticə» bloku (yalnız tələbə) —
`assets/js/topics.js`, boş olanda bölmə TAM gizlənir (bu, "hələ heç nə"
demək artıq siqnaldır, boş siyahı göstərmək mənasız). Real modellə
hələ sınanmayıb.

**PR 3 - Adaptiv test («zəif yerlərimi məşq et»).** `server/adaptive_quiz.py::build_adaptive_quiz`
PR 2-nin zəif mövzularından, tələbənin ARTIQ GÖRDÜYÜ banklardan (canlı
sessiya + ev tapşırığı — `topic_stats_for_student`-in eyni iki mənbəyi)
sual seçir — yeni kurs sərhədi yoxlaması lazım deyil, çünki bu banklar
onsuz da tələbənin əlçatan datasıdır. `difficulty_model` varsa (gün 15),
proqnozu 0.4-0.75 aralığına ən yaxın suallar üstünlük alır — çox asan
öyrətmir, çox çətin demoralizə edir. **Bu, QİYMƏTLƏNDİRİLƏN tapşırıq
DEYİL:** `GET /me/adaptive-quiz` düzgün cavab+izahı DAXİL qaytarır
(müəllimin redaktə ekranı ilə eyni, `list_live_questions`), heç nə
saxlanmır — yeni `attempt` cədvəli, yeni "tək cəhd" qaydası lazım
olmadı. Veb: `adaptiv.html` (sual-sual client-tərəfli, server round-trip
yoxdur), `profil.html`-in zəif mövzu bloku zəif mövzu varsa «Zəif
yerlərimi məşq et» düyməsini göstərir. Real modellə hələ sınanmayıb.

Bununla Faza 2 («Sokratik mentor + adaptiv öyrənmə») planın 3 PR-i
tamamlandı (PR 1 #65, PR 2 #66, PR 3 — bax PR siyahısı).

## Notion sualları → kumulyativ quiz (2026-12-06)

Mentor (AI -Quantum kursu, «Afina» qrupu) hər dərsdən əvvəl ƏVVƏLKİ BÜTÜN dərsləri
əhatə edən canlı quiz keçir. Sual mənbəyi Notion-dakı «Quiz sual bankı»dır (5 variantlı
MCQ, hər sətir bir sual). AI generasiyası İŞLƏDİLMİR.

- **İdxal:** `POST /live/question-sets/import` (müəllim) - bir dərs = bir bank
  (`material_kind="import"`). Hər sualın `external_id`-si (Notion sətri) var: təkrar idxal
  sualı YENİLƏYİR, `prune=true` siyahıda olmayanı silir. Başqa növ banka idxal 409.
- **Kumulyativ quiz:** `POST /live/question-sets/cumulative` mənbə bankları DƏRS SIRASI
  ilə alır (sonuncu = son dərs). Seçim `server/cumulative_quiz.py`-dədir (saf funksiyalar):
  40% son dərsdən, qalanı əvvəlki dərslərə bərabər (ən böyük qalıq), hər qrupda 30/50/20
  çətinlik, çox səhv olunan sual daha ağır çəkilir (≥3 cavab: `1 + 2·səhv_faizi`, az
  datada 1.5), son 2 İŞLƏDİLMİŞ kumulyativ quizin sualları yalnız çatmayanda qayıdır.
  Nəticə adi bankdır (`material_kind="cumulative"`) - mövcud canlı sessiya/PIN/proyektor axını.
- **Statistika sualı izləyir:** kopyalanan suala `external_id` = açar (`external_id` və ya
  `q{id}`), ona görə bir sualın səhv faizi bütün kumulyativ banklardakı cavablardan yığılır.
- İdxal və kumulyativ banklar gündəlik AI yükləmə limitinə SAYILMIR.
- Sualda ```kod bloku``` və `inline kod` `question-text.js` ilə göstərilir (textContent).
- Veb: `muellim.html`-də «Əvvəlki dərslərdən təkrar quizi yığ» paneli. MCP:
  `import_questions`, `build_cumulative_quiz`.
- **Məlum risk:** sessiyası olan bankda sual silmək `question_index`-ləri sürüşdürür (köhnə risk).
- **Notion sinxronu (`POST /live/notion/sync`, `server/notion_sync.py`):** JSON əl ilə yüklənmir -
  server bazanı Notion API ilə (`NOTION_TOKEN`, `NOTION_QUIZ_DATA_SOURCE_ID`, versiya `2025-09-03`)
  özü oxuyur. Yalnız `Status = Hazır`; Qaralama/Arxiv bankdan silinir (prune). Bir dərs (`Dərs №`) =
  bir bank, bankın ünvanı `material_location = notion:<id>#ders=N`; ünvanlı bank yoxdursa açarları
  üst-üstə düşən əl ilə idxal olunmuş bank götürülür (ad saxlanır), o da yoxdursa «Dərs N · mövzu»
  yaranır. Yalnız Qaralama olan dərsin bankına toxunulmur. Pozuq sətir `skipped`-ə düşür, sinxronu
  dayandırmır. **Tələ:** Notion-a (MCP ilə) yazanda sətir əvvəlindəki adi boşluqlar itdi - `Kod`-da girinti
  NBSP ilə yazılır, sinxron onu boşluğa çevirir. Veb: təkrar quiz panelində «Notion-dan yenilə».
  MCP: `sync_notion`.
- **Telegram botu (`telegram_bot/`, systemd `masterai-bot`):** müəllim «ilk 3 dərsdən 12 sual» yazır →
  sinxron → kumulyativ bank → `TELEGRAM_QUIZ_CHAT` sinfində sessiya → PIN + tələbə/proyektor linki; sessiya
  bitəndə nəticəni özü yazır (izlənən sessiyalar `TELEGRAM_BOT_STATE_PATH`-dədir). Sessiyanı müəllim proyektorda
  özü başladır. Yalnız `TELEGRAM_ALLOWED_USER_IDS`. Token yoxdursa deploy botu qurmur. **Tələ:** systemd
  `EnvironmentFile` sətir sonundakı `# şərh`-i dəyərə qatır; `httpx` INFO jurnalı tokenli URL yazır (söndürülüb).

- **Quizdən sonra mentor təhlili (botda):** `GET /live/sessions/{id}/insights` (`server/session_insights.py`,
  saf funksiya, cavablardan HƏR DƏFƏ hesablanır - saxlanmış hesabata sahə əlavə edilmədi): mövzu üzrə faiz
  (mövzu = «Dərs N · Mövzu»), tələbənin zəif mövzuları (<50%, ən azı bir səhv), sinfin <60% aldığı mövzular
  və şübhəli suallar (≥3 cavab: heç kim düzgün deyil və ya bir səhv variant düzgündən çox VƏ yarıdan çox).
  Bot şübhəli sualı «Arxiv et»/«Saxla» düyməsi ilə göndərir → `POST /live/notion/questions/{key}/status`
  Notion-da Status-u dəyişir (integration-da «Update content» icazəsi lazımdır, yoxsa 502 + izah).
  `TELEGRAM_GROUP_CHAT_ID` varsa tələbə qrupuna yalnız ortalama + ilk üçlük gedir; qrupda bot yalnız
  `/id`-ə cavab verir.
- **Tələbə hesabları (bot):** `/devet` dəvət kodlu qeydiyyat linki, yeni qoşulma istəkləri «Təsdiqlə/Rədd et»
  düyməsi ilə bir dəfə gəlir (`notified` state-də), `/istekler`.
- **AI qaralamaları (bot, `telegram_bot/drafts.py`):** Notion dərs səhifəsinin linki + «N-ci dərs» → səhifə
  mətni (alt səhifələr YOX) → mövcud pipeline → Notion-a `Qaralama` (`Açar = ai{N}-{hash}`) → hər sual
  «Təsdiq»(Hazır)/«Arxiv» düyməsi ilə. Tələ: `"İ".lower()` nöqtəli birləşmə verir, müqayisədə İ→i, I→ı.
- **Səhvlərdən ev tapşırığı:** `POST /live/sessions/{id}/followup` (`server/followup.py`, saf funksiya): quizdə səhv
  cavablanan suallar (ən çox səhv əvvəl) + həmin mövzuların quizdə OLMAYAN suallarından (import bankları) yeni bank
  (`material_kind="followup"`, kumulyativ «son quizlər» istisnasına düşmür) → sinfə ev tapşırığı + çat bildirişi.
  <3 sual → 400. Botda nəticədən sonra «Ev tapşırığı ver» düyməsi (yalnız səhv olanda). Veb: `sessiyalar.html`-də «Sessiya bitdi» kartında sual sayı + gün sahəsi və düymə (`followup.js`); bot əvvəl sessiyanı yalnız ÖZÜ yaratdıqda izləyirdi; 2026-12-07-dən `GET /live/sessions` (müəllimin siniflərinin son sessiyaları) ilə saytdan açılanı da izləyir (`Bot.adopt_site_sessions`, ilk baxışda köhnələr xəbərsiz keçilir, `State.seen`).
- **Dərsdən əvvəl xatırlatma (bot, `telegram_bot/reminders.py`):** MasterAI dərsləri + `.env` həftəlik cədvəli
  (`TELEGRAM_LESSON_SCHEDULE`, Bakı vaxtı), `TELEGRAM_REMIND_MINUTES` əvvəl müəllimə bir dəfə + «quiz:…» düymələri;
  qrupa yalnız `TELEGRAM_GROUP_REMINDER=true` ilə.
- **Tələbə kodu (bot, `telegram_bot/codecheck.py`):** müəllim `.py` faylını bota göndərir, başlıqda `yoxla <tapşırıq> <ad>` →
  `code_checker` Docker sandbox-u (gün 19) testlərlə yoxlayır, `3/5 (60%)` + kəsilən testlər. YALNIZ `CODE_CHECKER_ENABLED=true`
  olanda deploy Docker qurur (~600 MB, disk <1.5 GB boşdursa atlanır); AutoGen rəyi serverdə YOXDUR.
- **Konspekt + flashcard (bot):** `<link> N-ci dərs konspekt` → sualsız `text` bankı (avtomatik konspekt) → 15 kart →
  önizləmə + «Sinfə dərc et» (konspekt + kartlar; tutor dərc olunmuş konspekti görür). İş `materials` state-dədir.

## Server silindi, sıfırdan qurulma (2026-10-30)

DigitalOcean hesabı ödənişə görə dayandırıldı, droplet SİLİNDİ — onunla
birlikdə bütün bazalar (`data/*.db`) və eyni maşındakı digər servislər.
Yeni droplet üçün bir skript: `deploy/rebuild_droplet.sh` (firewall,
swap, jurnal limiti, tesseract-aze, rəsmi Chrome .deb, repo klonu
`/opt/masterai`-ə, `.env` - VARSA toxunulmur, systemd, sayt
`/opt/masterai-web`-ə, real nginx faylı, certbot). Təkrar işlətmək
təhlükəsizdir, yeniləmə yolu da odur. Monorepo (`/opt/pr-agent/repo`)
artıq İŞLƏDİLMİR.

Təzə bazada admin yoxdur: saytda qeydiyyat → `deploy/bootstrap_admin.py`
(müəllim + admin + sahib bayraqları birdən).

**Dərs:** serverdən kənarda backup YOX idi. Hesab dayandırılanda data
da getdi. İndi `deploy/backup_data.py` hər gecə 03:00 UTC-də
(`masterai-backup.timer`) bütün `*.db`-lərin sqlite `backup` API-si ilə
surətini + `uploads/`-u bir arxivə yığır, `/var/backups/masterai`-də
14 gün saxlayır və `.env`-də `BACKUP_TELEGRAM_BOT_TOKEN` +
`BACKUP_TELEGRAM_CHAT_ID` varsa Telegram-a göndərir (kənar nüsxə).
Açarlar yoxdursa jurnalda xəbərdarlıq var: surət YALNIZ serverdədir.
Telegram limiti 50 MB - arxiv böyüyəndə başqa yer lazım olacaq.

## Faza 3 «İdarəetmə paneli» (2026-11-03-dən)

**PR 1 - İnkişaf qrafikləri.** `server/progress_stats.py`: `weekly_percent`/
`subject_percent` TARİXÇƏ ilə EYNİ data mənbəyi üzərində qurulur
(`_history_entries_for_student`-in qaytardığı siyahı) — canlı sessiya +
ev tapşırığı nəticələrini HƏFTƏ (ISO, bazar ertəsi) və FƏNN üzrə
qruplaşdırıb faiz hesablayır. `attendance_stats_for_users` isə
`lesson_store`-dan: yalnız BİTMİŞ dərslər sayılır, məxrəc dərs × tələbə
sayıdır (hər tələbənin faizini ayrı hesablayıb ORTALAMAQDAN fərqlidir —
az dərsi olan tələbənin bir buraxması ortalamanı həddən artıq aşağı
salmasın). Dərs yoxdursa `percent: None` (`difficulty.js::statPercent`-in
eyni qaydası — uydurma 0% göstərmək yanlış olardı).

`GET /me/progress` (tələbə, öz nəticəsi) və `GET /live/chats/{id}/progress`
(müəllim, sinif üzrə CƏM — `/chats/{id}/leaderboard`-ın eyni naxışı,
müəllim siyahıdan çıxarılır) EYNİ formanı qaytarır. Qrafik üçün yeni
komponent YAZILMADI — mövcud `.progress`/`.progress__fill` zolağı
(`assets/js/progress-stats.js`) kifayət etdi, build addımsız sayt
qaydasına uyğun. Veb: `profil.html`-də (tələbə) və `hesabatlar.html`-də
(müəllim, mövcud çat seçicisinə bağlı — ayrıca forma lazım olmadı) bir
kart. Real modellə hələ sınanmayıb (bu PR AI çağırmır, test datası
kifayətdir).

**PR 2 - Tapşırıq müzakirəsi.** Hər ev tapşırığının öz müzakirə mövzusu
var — sinif çatından QƏSDƏN AYRI: "bu sualda nəyi buraxdım" kimi
suallar ümumi çatı doldurmasın. Yeni cədvəl `homework_discussion_messages`
(`server/homework_store.py`, `message_store.py`-nin eyni sadə naxışı -
AI/status sahəsi yoxdur, sadəcə mətn). İcazə `create_homework_assignment`-in
eyni qaydasıdır: tapşırığı yaradan müəllim VƏ çatın hər üzvü (tələbə
daxil) yaza/oxuya bilər - `_require_assignment_chat_member`.
`POST/GET /homework/assignments/{id}/discussion`. Veb: `tapsiriq.html`-də
(tələbə) quiz vəziyyətindən ASILI OLMAYARAQ həmişə görünən bölmə,
`hesabatlar.html`-də (müəllim) hər tapşırıq kartında açılan panel -
mesajlar YALNIZ panel açılanda yüklənir (`<details>` `toggle` + `once`),
hər tapşırıq üçün əvvəlcədən sorğu getməsin.

**PR 3 - Ödəniş izləməsi (Faza 3-ün son addımı).** `server/payment_store.py`:
yeni baza (`PAYMENTS_DB_PATH`), iki cədvəl - `payment_fees` (hər çat+tələbə
üçün aylıq məbləğ) və `payment_records` (hər ay üçün "ödədi" qeydi) AYRI,
çünki məbləğ sonra dəyişsə keçmiş ayların qeydi təhrif olunmamalıdır.
**Onlayn kartla ödəniş bu fazada QƏSDƏN YOX** (bax plan sənədi, "Qərar
tələb edən suallar" §2 - yerli ödəniş provayderi ilə müqavilə/VÖEN tələb
edir). `POST .../payments/fee`, `GET .../payments?month=YYYY-AA` (ay
YOXDURSA server UTC-də cari ay), `POST .../payments/mark` (məbləğ
YAZILMASA fee-dən götürülür, fee də yoxdursa 400), `DELETE .../payments`
(ləğv), `POST .../{student_id}/remind`. Hamısı `Depends(get_current_teacher)`
+ "bu çatın üzvüsən" yoxlaması - `/live/` prefiksindəki HƏR endpoint
müəllim qapısından keçməlidir (`test_live_authorization.py`), əvvəlcə
`get_current_user` + əl ilə `is_teacher` yoxlaması yazılmışdı, test
dərhal tutdu. **Xatırlatma DM DEYİL** - sinif çatına yazılır
(`_announce_in_chat`-ın eyni funksiyası): birbaşa mesaj dostluq şərtinə
bağlıdır, müəllim-tələbə arasında bu şərt həmişə yoxdur. Veb:
`hesabatlar.html`-də mövcud çat seçicisinə bağlı yeni bölmə, ay seçicisi
(`<input type="month">`, defolt cari ay), hər tələbə üçün məbləğ sahəsi +
"Ödədi"/"Xatırlat" (məbləğ yoxdursa söndürülüb) və ödənmişsə "Ləğv et".

Bununla Faza 3 («İdarəetmə paneli») planın 3 PR-i tamamlandı — bax PR
siyahısı. Heç biri real istifadədə (real tələbə/müəllim) hələ sınanmayıb.

## Faza 4 «Lövhə, dərs yazısı və YouTube təkrarı» (2026-11-06-dan)

**PR 1 - interaktiv lövhə.** Dərs otağında (`dars.html`) müəllim kətanda
çəkir, xətt parçaları LiveKit **data kanalı** ilə (`publishData`,
`topic: 'board'`) tələbələrə canlı gedir - yeni backend endpoint YOXDUR,
LiveKit token-i artıq `canPublishData: true` idi (gün 2). Koordinatlar
[0,1]-ə normallaşdırılır (`web/assets/js/whiteboard.js`) ki, müəllimin
monitoru ilə tələbənin telefonu arasında kətan ölçüsü fərqi xətləri
korlamasın; hər tərəfdəki kətan sabit `1600x900` daxili ölçüdə saxlanır,
CSS-də ekrana uyğunlaşır. Panel bağlı olanda da gələn seqmentlər
`boardState`-ə yığılır (itmir), açılanda `replay` ilə yenidən çəkilir -
yəni gec açan tələbə əvvəlki xətləri də görür.

**Dərs bitəndə lövhə MÖVCUD OCR axınına gedir:** kətan `canvas.toBlob()`
ilə PNG-ə çevrilib eyni `POST /live/lessons/{id}/board` endpoint-inə
(gün 7, foto lövhə üçün yazılmış) göndərilir - ikinci bir yol yazılmadı,
tesseract mətni dərs mətninə "Lövhədən:" başlığı ilə əlavə olunur. Boş
lövhə (heç nə çəkilməyib) göndərilmir. Yükləmə uğursuz olsa dərsi
bitirməyi bloklamır (müəllim foto kimi də yükləyə bilər).

Yeni `--color-paper` tokeni (#FFFFFF, HƏR İKİ temada sabit) əlavə
olundu - lövhə həqiqi ağ kağız kimi qalmalıdır, tünd rejimdə də.

**PR 2 - video yazısı (LiveKit Egress).** `server/egress.py`: Egress
LiveKit Cloud-un özündə işləyir, faylı birbaşa S3-uyğun bucket-ə yazır
(bizim 2 GB-lıq VPS-dən keçmir) - `S3Upload`-un `endpoint`+
`force_path_style` sahələri DigitalOcean Spaces (və Minio/R2) üçündür,
VPS artıq DigitalOcean-dadır. Açarlar (`EGRESS_S3_BUCKET/_REGION/
_ACCESS_KEY/_SECRET`, `.env.example`) yoxdursa video yazısı söndürülmüş
sayılır (`POST /live/lessons/{id}/recording/start` → 503) - gün 2-nin
`LIVEKIT_*` açarları ilə EYNİ fəlsəfə, yəni bu PR-ı yazmaq istifadəçiyə
heç nəyə başa gəlmir, yalnız açarları qoyanda işə düşür. `recording/stop`
dərhal "hazır" demir (`recording_status="processing"`) - fayl S3-ə hələ
yüklənir, `POST /live/egress/webhook` (LiveKit-in özü çağırır, imza ilə
yoxlanır - `verify_webhook`, istifadəçi tokeni YOXDUR, ona görə
`PUBLIC_ROUTES`-dadır) nəticəni (`ready`+url və ya `failed`) yazır.
`lesson_store.py`-a üç sahə (`recording_status/_egress_id/_url`), eyni
additiv `ALTER TABLE` naxışı. Veb: `dars.html`-də müəllimə «Video
yazısı» düyməsi (canlı onlayn dərsdə), dərsi bitirəndə yazı gedirsə
əvvəlcə dayandırılır. **Tapılan real bug:** `livekit-api`-nin
`WebhookReceiver`-i konstruktora birbaşa `(api_key, api_secret)` yox,
`TokenVerifier` instansı gözləyir - kodu yazarkən paketin həqiqi API-si
yoxlanmadan (sənəddən/yaddaşdan) yazılsaydı bu, YALNIZ real bir webhook
sorğusu gələndə üzə çıxardı; sandbox-da `livekit-api` quraşdırılıb
introspeksiya ilə tapıldı, test (`test_lesson_recording.py`) real
imzalı JWT ilə webhook-u sınayır (saxta deyil). YouTube-a avtomatik
yükləmə (plandakı 3-cü bənd) hələ başlanmayıb - Google OAuth qurulumu
ayrı qərardır. Real modellə/real dərs otağında hələ sınanmayıb.

## Faza 5 «White-label» (2026-11-07-dən)

Plan (https://claude.ai/artifact/1rqSVUS6zha6bR6PjkGAt7) hər kursun adı,
loqosu VƏ əsas rəngini sahib panelindən vermini nəzərdə tutur. **PR 1
yalnız adı (mövcud idi) + loqoyu edir, rəngi QƏSDƏN XARİC EDİR:**
dizayn sisteminin WCAG AA kontrast təminatı (`tokens.css` + axe-core
tarixçəsi, bax yuxarı «Saytın yenidən dizaynı» bölməsinin PR 8-i)
SABİT palitraya qarşı sınanıb - sahibin özbaşına rəng yazması bu
təminatı sükutla poza bilər, kontrast yoxlaması mexanizmi olmadan bu
risklidir. Rəng ayrıca dizayn qərarı tələb edir, bu PR-da yoxdur.

`courses.logo_url` (additiv `ALTER TABLE`, nullable) `GET /me/course`
ilə HƏR kurs üzvünə (tələbə daxil - loqo hamıya görünməlidir, mövcud
`join_code` sahəsi kimi yalnız müəllimə məxsus deyil) və sahib panelinə
(`PATCH /owner/courses/{id}`, `GET /owner/courses`) açılır. Link
`http(s)://` ilə başlamalıdır (Pydantic validator, `javascript:`
kimi sxemləri rədd edir). `sahib.html`-də mövcud «Limitlər» bölməsi
«Limitlər və loqo» oldu - loqo sahəsi + önizləmə.

Tətbiqin üst zolağında (`nav.js::applyCourseBranding`) kursun loqosu
varsa mətn loqosu («MasterAI») onunla ƏVƏZ OLUNUR, yoxdursa toxunulmur
- defolt kurs (#1) üçün heç nə dəyişmir. `page-shell.js` kursu artıq
HƏR istifadəçi üçün gətirir (əvvəl yalnız müəllimin abunə bitmə
bannerı üçün, `is_teacher`-ə bağlı idi) - banner göstərilməsi hələ də
yalnız müəllimdədir, sadəcə sorğu TƏKRARLANMIR.

Planın «ilk B2B pilot müştərisi hansı olacaq» sualı hələ CAVABSIZDIR -
bu PR mexanizmi ümumi edir, konkret müştəriyə tətbiqi gözləyir.

**Brauzerdə sınanıb (2026-11-07, lokal, saxta loqo linki ilə):** sahib
loqonu yazır → API-də saxlanılır → həm müəllim, həm tələbə zolağında
mətn loqosu `<img>` ilə əvəz olunur → sahib loqonu silir → mətn loqosu
qayıdır. JS xətası yoxdur. Real loqo şəkli və produksiyada hələ
sınanmayıb.

## Kurs Kassası (2026-11-15-dən, 5-ci + 6-cı ay)

Bazar araşdırmasından sonra istifadəçi C istiqamətini seçdi: kurs sahibi üçün
maliyyə paneli (ödəniş, borc, gəlir, şagird itkisi proqnozu, qəbz oxuyucu).
Plan və bazar: https://claude.ai/artifact/QYJUZWQv4nF8Pg4gUoCg81. Spec:
`docs/superpowers/specs/2026-11-15-kurs-kassasi-design.md`.

**Addım 1 - data və hədəf.** `ml/churn/` (yalnız stdlib): `schema.py` masterai
cədvəllərinin sütunlarını təkrarlayır, `synth.py` sintetik kurs yaradır,
`dataset.py` hər ayın 1-i üçün şagird sətirləri qurur. `churned = 1`: 30 gündə bu
ayın ödənişi də, fəaliyyət də yoxdur; dərsə gəlib ödəməyən BORCLUDUR, itki deyil.
Leakage: əlamətlər `cut(tables, t)`-dən sonra hesablanır, ödəniş `month`-a görə
YOX, `paid_at`-a görə kəsilir (test var). Proqramın bitməsi (abituriyent iyun,
magistr may) itki sayılmır. `truth` cədvəli yalnız generatorun yoxlanmasıdır.
Real data hələ yoxdur: Master NR 1-in anonim ödəniş cədvəli soruşulub.

**Addım 2 - Kassa paneli.** `web/kassa.html` (Hesabatlar səhifəsindən, yalnız
`is_admin`-ə görünən «Kassa» düyməsi). Hesablama `server/kassa.py`-dədir (saf
funksiya, `tests/server/test_kassa.py`), `/live/kassa*` yalnız store-lardan yığır.
Qaydalar: aylıq məbləği olmayan tələbə borca düşmür (ayrıca sayılır); ay bitəndən
sonra qoşulan o ay üçün ödəmir; 2+ ay ödəməyən `likely_left` işarələnir.
Endpoint-lərdə ardıcıllıq: əvvəl kurs sərhədi (404), sonra rəhbər yoxlaması (403).
Rəhbər qrup üzvü olmadan «Ödədi»/«Xatırlat» edə bilər. Xərclər `payments.db`-də
`expenses` cədvəlindədir (kursa bağlı). Məlum sadələşdirmə: keçmiş ayların
«gözlənilən» dəyəri cari məbləğlə hesablanır, `payment_fees` tarixçə saxlamır.

**Addım 3 - sklearn modeli.** `ml/churn/train.py` (vaxta görə bölgü, `C` yalnız
train aylarında seçilir), `ml/churn/model.py` JSON modeli saf Python ilə hesablayır.
sklearn serverə QOYULMUR: `requirements-ml.txt`-dədir, CI-da ayrıca addımla
quraşdırılır. Nəticə: sintetik datada model «neçə gündür susub» sıralamasını
ÜSTƏLƏMİR (zəng siyahısında 84% vs 86%). Kassaya qoşulmayıb; addım 4 (feature
engineering) bunu keçməyə çalışır.

**Addım 4 - trend əlamətləri + PyTorch.** `dataset.ENGINEERED` (11 əlamət,
`FEATURES_V2`), `ml/churn/sequence.py` (6 aylıq sıra), `ml/churn/deep.py` (MLP, GRU).
`FEATURES`-in sırası DƏYİŞMƏMƏLİDİR (JSON model ona bağlıdır), yeni əlamət yalnız
`ENGINEERED`-ə əlavə olunur. Nəticə: heç biri qaydanı keçmədi; qaçırılan gedənlərin
çoxu kəsikdən əvvəlki 14 gündə artıq getmişdi, yəni həftəlik yoxlama hipotezi var.

**Addım 5 - qəbz oxuyucusu (QLoRA + vLLM).** Kassada «Qəbzi oxu»:
`POST /live/kassa/receipt` (yalnız rəhbər, HEÇ NƏ yazmır) → məbləğ, tarix, ödəyən,
kart, ay, şagird + qeydiyyatdan namizədlər (`kassa.match_receipt`: ad + ödəyənin
soyadı, `receipt_month`: ilin sonu/başı keçidi) + `paid` (həmin ay artıq ödənib).
Təsdiq mövcud `/live/kassa/mark` ilədir. `pipeline/receipt_reader.py`: LLM cavabı
`grounded`-dan keçir (mətndə olmayan məbləğ → bütün cavab atılır, qaydalara düşülür).
**Qəbz mətni defolt olaraq kənar LLM-ə GETMİR:** yalnız `VLLM_RECEIPT_MODEL`
(öz GPU), Groq/Claude `RECEIPT_ALLOW_EXTERNAL_LLM=true` ilə. Data sintetikdir
(`ml/receipts/`), 2 mətn növü öyrətməyə düşmür; qaydalı baza görülən növlərdə 91%,
görülməyənlərdə 50%. `ml/qlora_receipts.ipynb` (Qwen2.5-1.5B, Colab T4, bir fayl, Drive-a yazır) adapteri
`ml/receipts/compare.py` ilə `evals.kassa`-nın EYNİ qəbzlərində qaydalar (92/50) və Groq (88/100, 60 qəbz)
ilə müqayisə edir; serve ayrıdır (`ml/vllm_receipts.ipynb`). QLoRA rəqəmi hələ YOXDUR - Colab-da alınmalıdır.
Python-da `"iyul".capitalize()` «Iyul» verir (İ yox): `synth.az_capitalize`,
müqayisə həmişə `normalize` ilə.

**Addım 6 - Kassa agentləri (CrewAI + AutoGen + guardrails).** `kassa_agents/`, rəhbərin
kompüterində (serverə QOYULMUR, `report` CrewAI venv-i, `ask` AutoGen venv-i ilə). Data
`GET /live/kassa`-dan rəhbərin tokeni ilə, agentlər heç nə yazmır. `report_crew.py`:
Maliyyə analitiki → Risk analitiki → Hesabat redaktoru (`MasterAILLM`). `sql_team.py`:
SQL analitiki (`run_sql` aləti) + Yoxlayıcı («YEKUN»). Qoruyucu qat `facts.py`-dədir (stdlib,
CI): ad LLM-ə GETMİR (`anonymize`, sualda da `alias_names`), mənbədə olmayan rəqəmli cümlə
atılır (`ground_report`; «2. Şagird 2: ...» kimi siyahı nömrəsi cümlə sayılmır), SQL yaddaşdakı
anonim SURƏTƏ gedir və sqlite authorizer yalnız oxumağa icazə verir, injection
`guardrails.check_input`-la. AutoGen testində `ReplayChatCompletionClient`-ə
`model_info={"function_calling": True, ...}` verilməlidir, yoxsa alətli agent qurulmur.

**Addım 7 - vahid eval.** `python -m evals.kassa` (`--live`, `--check`, `--out`): zəng siyahısı
(qayda vs model, sklearn varsa), qəbz (qaydalar görülən 92% / görülməyən 50%; `--live` LLM yolu),
qoruyucu qat (`kassa_agents.jsonl`, hədlər `KASSA_GATES`), `--live` «Kassaya sual» cavabı SQL
həqiqəti ilə (`kassa_qa.jsonl`: `expected_sql` anonim surətdə işləyir, cavab sabit yazılmır) və
aylıq hesabat. Olmayan venv/açar hissəni «keçildi» edir, hesabat yenə yazılır. İlk iş tapdı:
rəqəmin xülasədə OLMASI mənasını yoxlamır («gələn ay 3800 AZN olacaq» keçirdi) - rəqəmli proqnoz
cümləsi indi atılır (`facts._FORECAST`).

**Addım 8 - demo + pilot + təqdimat.** `deploy/kassa_demo.py --data-dir BOŞ_QOVLUQ`: 3 qrup,
40 uydurma şagird, 6 ay ödəniş və xərc, 3 nəfər ödəməyi kəsib; `.db` olan qovluğa YAZMIR,
`demo.env` serverin HƏR bazasını ora yönəldir (yoxsa qalanı iş qovluğunda yaranır). Pilot
planı, ölçülər, qiymət: `deploy/KASSA_PILOT.md`. Ödənişin `paid_at`-i SQL ilə keçmişə yazılır
(store `now` qoyur). Rəqəmlər sintetikdir - görüşdə də belə deyilir.

**Pilot datası (2026-11-17, istifadəçi sintetik datanı seçdi).** `ml/churn/realistic.py`: iki
tədris ili, 10 qrup, ~190 şagird, mövsümi qəbul/itki, bayramlar, yay arası, 5 ödəniş vərdişi,
nağd/kart, qismən ödəniş, dost təsiri, səs-küy (unudulmuş üzv, məbləğsiz şagird), xərclər. Eyni
`Tables` formasıdır (`Program.ends_at`, `ChatMember.removed_at`, `students`, `expenses` əlavə
olundu; köhnə CSV-lər oxunur). `deploy/kassa_demo.py` defolt olaraq bunu yükləyir (`--simple` köhnə
40 şagird), `demo.env`-ə JWT açarı da yazır. Kassa dəyişikliyi: qismən ödəniş qalığı borcdur
(`paid_amount`), qrupdan çıxarılmış şagirdin ödənişi o ayın gözləniləninə də yazılır, `/live/kassa`
BÜTÜN qrupların qeydlərini oxuyur (boşaldılmış qrupun gəliri trenddən itməsin), 12 ay = «12+».
`evals.kassa` «1b» hissəsi: 5 seed × 2 ölçü, model YENƏ qaydanı keçmir (qayda+susan 82% (155/189), qayda+model
82% (154/189) tapır), pilot xülasəsində ad sızması 0. Seed başına itki 40-75 şagird arası dəyişir: tək seed
nəticəsinə etibar etmə.

**CSV/Excel importu (2026-11-19).** Kassada «Fayldan yüklə»: `POST /live/kassa/import` (yalnız rəhbər,
multipart `file` + `apply`). Hər sətir bir şagirdin bir ayıdır (`qrup`, `şagird` məcburi; `email`, `aylıq məbləğ`,
`qoşulma tarixi`, `ay`, `ödənilən`, `ödəniş tarixi`, `borc`), başlıq adları ə/e, böyük/kiçik, boşluq fərqi ilə
tanınır. Əvvəl YOXLANIR (`apply=false`: sətir+sütun ilə xətalar, xəbərdarlıqlar, nə yaradılacaq), xəta varsa
heç nə yazılmır. Borc ayrıca yazılmır: boş `ödənilən` = o ay ödənməyib, `borc` sütunu yalnız yoxlamadır. Yeni
şagird şifrəsiz hesabla yaradılır (`@kassa-import.invalid`, yer limiti əvvəlcədən yoxlanır); qrupda eyni adlı iki
şagird varsa email tələb olunur. Qoşulma tarixi yoxdursa faylın ilk ayı (yoxsa keçmiş aylar borca düşməzdi);
ödəniş tarixi `paid_at`-ə yazılır (churn datası üçün). Faylda 0, bazada ödənmiş ay SİLİNMİR. Təkrar import
təhlükəsizdir. Şablonlar statikdir (`web/assets/templates/`), `python -m server.kassa_import` ilə yenilənir, test
fərqi tutur. Excel üçün `openpyxl` `requirements.txt`-dədir. Real Master NR 1 faylı ilə hələ sınanmayıb.

## Səhv Detektivi (2026-11-18)

Ayrı repoda öyrədilmiş QLoRA modeli (Qwen2.5-1.5B, v3) masterai-yə qoşuldu: şagirdin addım-addım
həllində ilk səhv addım + səhv növü (riyaziyyat 8, məntiq 6). `pipeline/sehv_detektivi/`, marşrut
`GET/POST /me/diagnose`, səhifə `web/sehv.html` («Həllimi yoxla», tutordan link). Ətraflı:
`pipeline/sehv_detektivi/README.md`.

- **Adapter repoda DEYİL** (Drive). Backend `.env`-dən: `SEHV_VLLM_MODEL` (+ `VLLM_BASE_URL`, qəbz
  oxuyucusu ilə eyni vLLM, `--lora-modules sehv=...`) və ya `SEHV_ADAPTER_PATH` (lokal/HF, torch lazımdır,
  SERVERƏ QOYULMUR). Heç biri yoxdursa yalnız sympy işləyir.
- **«Yoxlanmadı» ≠ «düzgündür»:** model yox + sympy oxumur → `status="unknown"`; model olmayan addım
  qaytarsa da `unknown`. Model düşəndə məntiq həllinə 503, riyazi zəncirə sympy cavabı.
- Yalnız modelin tapdığı səhv (`source="model"`) TƏKLİFDİR (v3 yalançı həyəcan 0.41), UI bunu yazır.
- Kalibrasiya eşiyi `SEHV_NULL_THRESHOLD` (defolt söndürülü, `05_kalibrasiya.ipynb` gözlənilir); yalnız
  lokal backend `p_null` hesablayır, vLLM-də eşik tətbiq olunmur.
- Prompt təlimlə bayt-bayt eynidir (test hash ilə). sympy golden-də 46/100-ü oxuyur, 0 ziddiyyət.
- Brauzerdə tutuldu: səhifə sətirləri «2) = 2/5» kimi göndərirdi, sympy oxumurdu və nəticə «yoxlanmadı»
  çıxırdı. Nömrə indi serverdə atılır; «2.5 + 1» onluq kəsr kimi qalır (nöqtədən sonra boşluq şərtdir).
- Ölçmə: `python -m evals.sehv` (golden `evals/datasets/sehv_golden.jsonl`; sympy / model / model+sympy, «yoxlanmadı»
  səhv sayılır). Real model: `ml/vllm_sehv.ipynb` (Colab, Drive-dan v3 + qəbz adapteri, eval, tunel, `.env` sətirləri).
- 2026-11-19: Colab Python 3.13-ə keçdi, `vllm==0.6.6.post1` quraşdırılmadı (torchvision 0.20.1 yoxdur). vLLM
  artıq pinlənmir; qalxmasa notebook eyni API-ni verən `ml/sehv_serve.py`-yə (transformers, stdlib server) keçir.
- **Real nəticə (2026-11-19, Colab T4, vLLM son versiya, golden 100):** model+sympy addım 78%, var/yox 84%,
  yalançı həyəcan 19% (hədəf <20%), buraxılan 15%; riyaziyyat 98%/0% yalançı, məntiq 55%/33% yalançı.
  Yalnız model: yalançı həyəcan 31% (HF generate ilə 0.41 idi). Qalan iş məntiqdədir (sympy oxumur).

## Düzgün cavab uzunluğu ilə özünü verməməlidir (2026-10-30)

Real istifadədə tapıldı: AI düzgün variantı izahlı və uzun yazırdı,
tələbə materialı bilmədən ən uzun variantı seçirdi. İki təbəqə:
1. İnsan prompt şablonuna qayda: 5 variant təxminən eyni uzunluqda,
   düzgün cavab ən uzun olmasın (`test_course_profiles` hash-i qəsdən
   yeniləndi).
2. `quality.answer_stands_out`: düzgün variant ən uzundur, səhvlərin
   ortasından ≥1.4 dəfə VƏ ≥10 simvol uzundur. `prefer_balanced` belə
   sualları sona keçirir; generasiya ~25% artıq sual istəyir ki, artıq
   olanda onlar düşsün. Sual çatmasa bank boş qalmasın deyə saxlanılır.
Yalnız YENİ yükləmələrə təsir edir.

**Uğursuz material bildirişi (2026-10-31):** n8n köhnə serverlə
getdi, `ADMIN_WEBHOOK_URL` boşdur. `_notify_admin_webhook` indi
Telegram-a birbaşa da yazır: `ADMIN_TELEGRAM_BOT_TOKEN`/`_CHAT_ID`,
yoxdursa backup botunun açarları. Webhook varsa ikisi də gedir.

## Dərs xülasəsi (Faza 3, 2026-10-30)

Müəllim sual bankının materialından AI ilə qısa konspekt hazırlatdırır:
başlıq + giriş, 5-8 əsas fikir, açar terminlər, yadda saxlanmalı
rəqəm/tarix/maddələr, 3 özünü yoxla sualı (cavabı gizli).

**Axın:** yükləmə formasında «Dərs xülasəsi də hazırla» (defolt açıq)
və ya bank kartındakı «Xülasə» → `xulase.html?bank=ID`. Xülasə əvvəlcə
YALNIZ müəllimə görünür; müəllim oxuyur, lazım olsa redaktə edir, sonra
bir qrup çatına DƏRC edir. Tələbə onu `xulaseler.html`-də (alt panelin
5-ci bölməsi) görür, `xulase.html?id=ID`-də oxuyur, «Çap et / PDF» ilə
çap edir (`<style media="print">` qabığı gizlədir).

**Backend:** `pipeline/summary.py` (`summarize_material`),
`server/summary_store.py` (bir bank = bir xülasə, `summaries.db`,
`SUMMARIES_DB_PATH`). Müəllim marşrutları `/live/...summary*`, tələbə
marşrutları `/me/summaries` — QƏSDƏN `/me` altında: yeni üst səviyyəli
yol nginx siyahısına düşməli olardı, canlı nginx faylı isə avtomatik
yazılmır.

**Uzun material:** 12 000 simvoldan uzun mətndə sənəd boyu bərabər
paylanmış 6 hissədən qeyd çıxarılır, sonra bir xülasədə birləşir
(7 LLM çağırışı). Bütün sənədi bir sorğuya vermək Groq limitini aşır.

**Uydurmaya qarşı:** rəqəm daşıyan əsas fikir və faktda HƏR rəqəm
mənbə mətnində olmalıdır, yoxdursa maddə atılır (`ground`). Rəqəmsiz
cümlələrin doğruluğunu bu yoxlama tutmur — ona görə dərc müəllimin
əlindədir.

**Ardıcıllıq qəsdəndir:** yükləmədə xülasə suallardan SONRA işləyir,
paralel yox — link materialında hər emal Chrome açır və VPS-in yaddaşı
iki paralel Chrome-a çatmır. Dərc olunmuş xülasə yenidən yaradıla
bilmir (409): tələbənin oxuduğu mətn sükutla dəyişməməlidir.

**Çatda bildiriş (2026-11-01):** konspekt sinfə dərc olunanda və ev
tapşırığı veriləndə sinif çatına «Sistem» mesajı düşür və açıq çatlara
dərhal gedir (`_announce_in_chat`). Eyni sinfə təkrar dərc ikinci mesaj
YAZMIR (`dersler.html`-in «Tələbələrə göndər»i təkrar basıla bilər);
geri alıb yenidən dərc etmək yeni xəbərdir. Dərs başlayanda da (`start_lesson`) sinfə «Dərs başladı» yazılır: onlayn dərsdə «Bu gün → Qoşul», sinif dərsində QR göstərişi; artıq canlı dərsə təkrar başlat yazmır. Planlanmış dərs yarananda («Yeni dərs: ..., 05.11.2026, 10:00 (Bakı vaxtı), onlayn»), vaxtı və ya forması dəyişəndə («Dərs dəyişdi») və silinəndə («Dərs ləğv olundu») da yazılır; başlıq/qeyd düzəlişi və bitmiş dərsin vaxtı YAZILMIR. Vaxt serverdə sabit UTC+4 ilə (`_BAKU_TZ`) mətnə çevrilir: çat mesajı düz mətndir, brauzer onu yerli vaxta çevirmir. `course_planner push` hər dərs üçün bir mesaj yazır. «Bu gün»də tələbəyə son 14 gündə dərc
olunmuş ən yeni konspekt kartı görünür (`today.js::freshSummary`;
oxundu/oxunmadı izlənmir, ona görə müddət məhduddur, `/me/summaries`
sınsa ekranın qalanı açılır). Testlərdə mesaj store-u
`conftest.py`-də hər test üçün `:memory:`-dir, yoxsa iş qovluğundakı real
`messages.db`-yə yazardı.

## Çətinlik bölgüsü (Faza 2, 2026-10-30)

Müəllim sual bankı yaradanda üç faiz yazır: asan / orta / çətin (cəmi
100, defolt 30/50/20). Bölgü `question_sets.difficulty_mix`-də
(«30/50/20») saxlanır, hər sualın səviyyəsi `live_questions.difficulty`-də.

**Necə işləyir:** `pipeline/difficulty.py` hər chunk üçün saylı
təlimat (`prompt_note`) yazır, AI hər suala `difficulty` sahəsi
qoyur. Dedup və filtrdən sonra `select_by_mix` kvotaya görə seçir
(ən böyük qalıq metodu). Bir səviyyədə sual çatmasa, boşluq QONŞU
səviyyənin ARTIQ suallarından dolur, onun öz kvotasına toxunulmur.
Səviyyəsiz sual «orta» sayılır.

**Model səviyyəni səhv yazsa sual İTMİR:** `MCQQuestion`-dakı
validator dəyəri normallaşdırır (`cetin`, `hard` → `çətin`),
tanımadığını `None` edir.

**Bölgü seçilməyəndə prompt BAYT-BAYT köhnədir** —
`test_course_profiles` şablonu `{difficulty_note}` çıxarılmış halda
köhnə hash ilə müqayisə edir.

**Veb:** `muellim.html` formasında üç sahə + canlı «Cəmi» yoxlaması,
`suallar.html`-də hər kartda səviyyə nişanı, redaktədə seçici, yuxarıda
«N asan · N orta · N çətin (istənilən 30/50/20)». Ortaq məntiq
`assets/js/difficulty.js`. «Asan» nişanı QƏSDƏN yaşıl deyil — sual
kartında yaşıl «Düzgün» siqnalıdır.

**Hesabatda səviyyə üzrə nəticə:** canlı sessiyanın sonunda (host
ekranı, `report.by_difficulty`) və ev tapşırığı hesabatında
(`GET /homework/assignments/{id}/difficulty`) «Asan · 3 sual — 83%
düzgün». AI-nın «çətin» dediyi sualın real çətin olub-olmadığını
tələbələrin cavabları göstərir. Ev tapşırığı üçün AYRI marşrut qəsdəndir:
`/report` siyahı qaytarır, ona sahə əlavə etmək köhnə client-i sındırar.
Səviyyəsiz (köhnə) suallar ayrı sətirdədir, «orta»ya qatılmır; yalnız
səviyyəsiz sualı olan bankda blok göstərilmir. 2026-10-30-dan əvvəl
saxlanmış canlı hesabatlarda `by_difficulty` boşdur.

## Canlı Sinif Sessiyası (Faza 1 — Master NR 1 pilotu)

Mövcud tələbə-yönümlü sistemə TOXUNMADAN əlavə olunmuş paralel alt-sistem:
müəllim sual bankı yaradır → AI sualları çıxarır → canlı sessiya
başladır; tələbələr Kahoot-tərzi cavablayır.

**DİQQƏT — bu bölmənin bir hissəsi TARİXDİR.** Aşağıdakı PIN
istinadları 2026-09-07/09-08 tarixli vəziyyəti təsvir edir. **PIN axını
2026-09-11-də tamamilə silindi** (bax «Qrup çatı = sinif» bölməsi):
sessiya bir qrup çatına bağlıdır, müəllim onu çatdan başladır, tələbə
çatdakı «Qoşul» düyməsindən girir — nə PIN, nə ad yazılır, hesab
məcburidir. `qosul.html` və anonim iştirakçı yolu artıq yoxdur.

**2026-09-07 tarixində TAM UC-UCA REAL TEST edilib** (istifadəçinin real
Windows mühitində, real backend-ə qarşı): sual bankı yaradılması → AI-nın
real 3 sual çıxarması → PIN → tələbənin qoşulması → 3 sualın canlı
göstərilməsi/cavablanması → avtomatik keçid → sessiya bitməsi → host-un
"Sessiya hesabatı" ekranı (yekun sıralama + sual-sual təhlil) — HAMISI
düzgün işlədi. 343 backend test + 32 Flutter test, hamısı keçir.

**Çoxiştirakçılı yoxlama (2026-09-11, əvvəl AÇIQ idi):**
`deploy/diagnostics/live_session_load.mjs` ilə sınanır — N ayrı brauzer
konteksti (ayrı localStorage, ayrı WebSocket) EYNİ ANDA qoşulur və
EYNİ ANDA cavablayır. **PIN axını silindikdən sonra skript çat axınına
keçirildi** (hər tələbə API ilə qeydiyyatdan keçir, kod ilə istək
göndərir, müəllim toplu təsdiqləyir, sonra `sessiya.html?id=N`).

**25 iştirakçı ilə nəticə təmizdir (çat axını ilə təkrarlanıb):**

- hər 4 sualda `total_answers = 25` — heç bir cavab İTMƏYİB
- xal aralığı 0-4, sual sayını aşan yoxdur
- təkrar iştirakçı adı yoxdur, toplu təsdiq 25/25
- qoşulma müddəti ~10.8 saniyə (25 brauzer konteksti)
- server jurnalında **0 xəta** — `server/user_store.py`-dəki sqlite
  kilid narahatlığı bu yükdə ÖZÜNÜ GÖSTƏRMƏDİ

Skript nəticəni MƏTNDƏN yox, `/live/sessions/{id}/report` cavabından
yoxlayır və problem tapsa sıfırdan fərqli kodla çıxır.

**Bağlantı kəsilməsinə davamlılıq (2026-09-11, əvvəl HEÇ sınanmamışdı):**
`deploy/diagnostics/live_session_resilience.mjs` iki ssenarini yoxlayır.
Real sinifdə hər ikisi olur — telefon kilidlənir, müəllimin noutbuku
yuxuya gedir. `ReconnectingSocket` məhz bunun üçün yazılıb, amma heç
vaxt real sınanmamışdı.

- **Tələbənin bağlantısı kəsilib qayıdır:** cavabı və tərəqqisi
  qorunur, «Növbəti sual» işləyir, növbəti sualı cavablaya bilir, host
  gedişatı yenilənir.
  **DÜZƏLİŞ (2026-09-12): burada əvvəl «iştirakçı TƏKRARLANMIR (host-da
  yenə 2 nəfər)» yazılmışdı — bu YANLIŞ idi.** Skript iştirakçıları
  yalnız ÇAP edirdi, yoxlamırdı; nəticə ekrana baxıb qəbul edilmişdi.
  Real produksiyada (sessiya #31) bir tələbə bazada ÜÇ sətirlə göründü.
  Bax aşağı «Dərs: təkrarlanan iştirakçı».
- **MÜƏLLİMİN bağlantısı kəsilir:** tələbələr CAVABLAMAĞA DAVAM EDİR —
  **dərs dayanmır.** Host qayıdanda bağlantı «Bağlıdır» olur və gedişat
  siyahısı özü-özünə yetişir (kəsilmə müddətindəki cavabları göstərir).
  Yəni sessiya host-un soketinə bağlı DEYİL. Bu, pilot üçün vacib
  xəbərdir: müəllimin internetinin anlıq kəsilməsi dərsi öldürmür.

**Uc-uca İNSAN AXINI (2026-09-11):**
`deploy/diagnostics/chat_join_flow.mjs` — tələbə kodu ƏL İLƏ yazır,
müəllim təsdiq düyməsinə BASIR, tələbə çatda sessiyanı görüb qoşulur.
8 addımın hamısı təmiz: kiçik hərflə yazılan kod qəbul olunur, istək
üzvlük yaratmır, üzvə dəvət kodu göstərilmir, tələbə PIN və ad
YAZMADAN sessiyaya girir, lövhədə canlı sessiya xalı görünür, müəllim
lövhədə yoxdur.

**Bu nəyi İSBAT ETMİR:** bir maşındakı brauzer kontekstləridir — real
şəbəkə gecikməsi, mobil rabitə və ayrı-ayrı telefonlar yoxdur. Serverin
eyni anda gələn 25 bağlantını və cavabı düzgün emal etdiyi göstərilib,
şəbəkə davranışı YOX. Master NR 1 kursunda real sınaq dərsi hələ də
planlaşdırılmalıdır — amma artıq "heç sınanmayıb" vəziyyətindən çıxdıq.

Ətraflı tarixçə/qərarlar üçün bax
`.planning/2026-09-07-masterai-live-classroom/progress.md`.

**2026-09-08 tarixində sinxron model tam ləğv edilib (fərdi tempo):**
əvvəlki "hər kəs eyni sualda, 20san sayğac, hamı cavablayanda avtomatik
keçid" modeli əvəzinə indi hər tələbə öz "Növbəti sual" düyməsi ilə öz
sürəti ilə irəliləyir, müəllim sessiya başladanda ÜMUMİ bir vaxt
büdcəsi (defolt/seçim: 1-10 dəqiqə) təyin edir. Real Windows mühitində
(host konsolu vaxt limiti seçici + fərdi tərəqqi siyahısı, tələbə
mənual keçid) TAM TƏSDİQLƏNDİ. Ətraflı bax
`.planning/2026-09-08-masterai-live-session-pacing/progress.md`.

## PIN ilə qonaq qoşulması (2026-10-30)

09-11-də silinmiş PIN axını istifadəçinin istəyi ilə qayıtdı, çat axını
DA qalır. Sessiya yaranan kimi 6 rəqəmli PIN alır (`secrets`, bitməmiş
sessiyalar arasında unikal); müəllim konsolunda (`sessiyalar.html`)
PIN, link və «Linki kopyala» görünür.

- `GET /live/pin/{pin}` (hesabsız) — başlıq; sessiya ID-si qaytarılmır.
- `WS /ws/live/pin/{pin}/play?name=&guest=&token=` — token keçərlidir
  və tələbə sinif üzvüdürsə HESABLI qoşulur, əks halda ad + brauzer
  açarı (`guest_key`) ilə qonaq. Açar `live-pin.js`-də yaranır və
  `localStorage`-da qalır: yeniləyən qonaq EYNİ sətrə düşür.
- Qonaq sayı kursun `seat_limit`-i ilə (yoxdursa 200) məhdudlaşır;
  qayıdan qonaq limitə sayılmır. Səhv PIN: IP üzrə dəqiqədə 10.
- Lisenziya bağlıdırsa `waiting` sessiyaya qonaq buraxılmır, `active`
  sessiya sonuna qədər gedir (hesablı yolun eyni qaydası).
- Qonağın nəticəsi hesabatdadır; tarixçə, nişan, liderlik lövhəsi
  `user_id` üzrə qurulduğu üçün ora düşmür.
- 09-11 - 10-30 arası sessiyaların PIN-i boşdur — `get_by_pin('')`
  heç vaxt tapmır, konsolda PIN kartı gizli qalır.

Testlər: `tests/server/test_live_pin_join.py`, `web/tests/live-pin.test.js`.

## Ev Təkrarı Rejimi (Faza 2 — asinxron fərdi məşq)

Faza 1-in üzərinə paralel əlavə: müəllim mövcud bir sual bankını
(canlı sessiya üçün yaradılmış) bir qrup çata "ev tapşırığı" kimi son
tarixlə təyin edir (veb host konsolu VƏ mobil çat ekranı — hər ikisi
`is_teacher` bayrağı ilə açılır), tələbə "Tapşırıqlarım" ekranında görüb
öz sürəti ilə həll edir (WebSocket yoxdur, vaxt sayğacı yoxdur, hər
cavabdan sonra dərhal geri bildirim, fasilə/davam mümkün, tək cəhd),
müəllim "Tapşırıq hesabatları" ekranında hər tələbənin statusunu
(gözləyir/davam edir/tamamlanıb+xal) görür.

**2026-09-07 tarixində TAM UC-UCA REAL TEST edilib**: müəllim (veb)
"alma" sual bankından bir çata tapşırıq təyin etdi → tələbə (Android
emulyator, ayrı hesab) "Tapşırıqlarım"da gördü, açıb HƏLL ETDİ →
müəllim hesabatda REAL statusları gördü (özü "gözləyir", tələbə
"tamamlanıb" ✓). 381 backend test + 39 Flutter test, hamısı keçir.
Bu prosesdə real özü-özünə tapılan bir funksional boşluq (hesabata
baxmaq üçün UI unudulmuşdu) aşkarlanıb dərhal düzəldildi.

**Çata qoşulma UI-ı** (real testdə tapılan boşluq, dərhal düzəldildi):
çat siyahısı ekranına "Çata qoşul" ikonu əlavə olundu — çat ID-sini
(mövcud çat sətirlərinin subtitle-ında görünür) əl ilə yazıb özü-özünə
qoşulmaq mümkündür (`POST /chats/{id}/join`, mövcud backend
endpoint-i, dəyişiklik yoxdur).

Növbəti planlaşdırılan fazalar (istifadəçi ilə razılaşdırılıb): Fərdi
tələbə tarixçəsi, Çox-müəllimli idarəetmə, Sual redaktə/təsdiq ekranı.
Ətraflı tarixçə/qərarlar üçün bax
`.planning/2026-09-07-masterai-homework-mode/progress.md`.

## Fərdi tələbə tarixçəsi (Faza 3)

Faza 1+2-nin üzərinə: tələbənin canlı sessiya VƏ ev tapşırığı
nəticələri eyni xronoloji siyahıda birləşdirilir. Tələbə "Mənim
tarixçəm" ekranında öz nəticələrinə baxır, müəllim "Fərdi tələbə
tarixçəsi" ekranından (çat seç → üzv seç) istənilən tələbənin
tarixçəsinə baxır (yalnız ortaq çatı olan tələbələr üçün icazə verilir).

**Real arxitektura boşluğu tapılıb düzəldilib:** `live_participants`
əvvəllər `users`-a bağlı deyildi (PIN qoşulması qəsdən hesabsız idi).
Aralıq həll kimi join mesajına KÖNÜLLÜ `token` sahəsi əlavə olunmuşdu.

**2026-09-11-də bu tam bağlandı:** anonim yol silindi, token
MƏCBURİDİR, `add_participant` `user_id`-siz çağırıla bilmir. Yəni
`user_id IS NULL` olan sətir artıq YARANA BİLMƏZ; canlı bazadakı
köhnə anonim sətirlər qalır və `list_participations_for_user` onları
onsuz da qaytarmır.

**Vəziyyət (2026-09-07):** Tam uc-uca REAL test edilib (canlı sessiya +
ev tapşırığı + hər iki tərəfin — tələbə "Mənim tarixçəm", müəllim "Fərdi
tələbə tarixçəsi" — ekranları). Ətraflı bax
`.planning/2026-09-07-masterai-student-history/progress.md`.

**Veb versiyasında təsdiq (2026-09-11):** "join-after-login" zənciri
Flutter-dən veb-ə keçiddən sonra ilk dəfə uc-uca yoxlandı — daxil olmuş
tələbə PIN ilə qoşuldu, 4 sualı cavabladı, nəticə `tarixce.html`-də
göründü ("1 nəticə · 3/4 düzgün (75%)", növü "Canlı sessiya").

Həmin gün PIN axını silindi və zəncir daha da sadələşdi: tələbə onsuz
da daxil olmuş vəziyyətdə çatdan qoşulur, yəni «könüllü token»
anlayışı qalmadı — hər nəticə bir hesaba bağlıdır.

## Çox-müəllimli idarəetmə (Faza 4)

Ayrıca `is_admin` bayrağı (`is_teacher`-in eyni `ALTER TABLE` naxışı) —
`is_admin` istifadəçilər tətbiq daxilindən (`POST /admin/teachers`,
e-poçtla) başqa bir istifadəçini müəllim edir/çıxarır. **Diqqət:** bu,
mövcud `require_admin` (API-açarlı, `ADMIN_API_KEY`, n8n
avtomatlaşdırması üçün, `/admin/stats`) İLƏ QARIŞDIRILMAMALIDIR — tamam
ayrı iki icazə mexanizmidir.

**Bootstrap problemi:** `is_admin` hamıda `false` başlayır — İLK admin
mütləq VPS-də əl ilə (`UserStore.set_admin`, `set_teacher`-in eyni
naxışı) təyin edilməlidir, tətbiq daxilindən heç vaxt ilk admin yaradıla
bilməz.

**Vəziyyət (2026-09-07):** Tam uc-uca REAL test edilib (bootstrap admin
təyinatı VPS-də, e-poçtla müəllim təyini, müəllim siyahısının
göstərilməsi). Ətraflı bax
`.planning/2026-09-07-masterai-multi-teacher-management/progress.md`.

## Sual redaktə/təsdiq ekranı (Faza 5)

Müəllim veb host konsolunda "Hazırdır" statuslu hər sual bankının
sualları siyahısına baxıb hər hansı birinin mətnini, 5 variantını,
düzgün cavabını və izahını redaktə edir və ya silir. Məcburi təsdiq
addımı YOXDUR — sual bankı indiki kimi "ready" olan kimi dərhal
sessiya/tapşırıq üçün istifadə oluna bilər, redaktə isteğe bağlıdır.

**Vəziyyət (2026-09-07):** Tam uc-uca REAL test edilib (sual mətni/
variant/düzgün cavab dəyişdirilib saxlanılıb). Bununla istifadəçinin
orijinal 4-fazalı roadmap-ı (Ev Təkrarı Rejimi → Fərdi tələbə
tarixçəsi → Çox-müəllimli idarəetmə → Sual redaktə/təsdiq) TAM başa
çatdı. Ətraflı bax
`.planning/2026-09-07-masterai-question-edit/progress.md`.

## Nailiyyət nişanları + Liderlik lövhəsi (Faza 6)

Vizual dizayn yenilənməsindən (aşağı bax) sonra brainstorming skill-i ilə
razılaşdırılan ikinci layihə: 5 sabit nişan (`ilk_addim`, `yuz_faiz`,
`fenn_ustasi`, `suretli_eqli`, `silsile_5`) mövcud tarixçə datasından
TƏNBƏL (hər `GET /badges/me` çağırışında yenidən) hesablanır, tələbə
"Mənim tarixçəm" ekranındakı 🏆 ikonundan "Nailiyyətlərim" ekranına
baxır. Hər qrup çatının içindəki 🏆 ikonu isə o çatın liderlik lövhəsini
açır. **2026-09-11-ə qədər yalnız ev tapşırığı xalları sayılırdı**
(canlı sessiyalar heç bir çata bağlı deyildi). Sessiya çata bağlandıqdan
sonra lövhə hər iki mənbəni toplayır və müəllim siyahıdan çıxarılır —
bax «Qrup çatı = sinif» alt-layihəsi.

**Vəziyyət (2026-09-08):** Backend 461/461 pytest (bu sandbox-da real
icra) + Flutter tərəfi istifadəçinin real Windows mühitində tam
uc-uca TƏSDİQLƏNDİ (Nailiyyətlərim + Liderlik lövhəsi ekranları hər
ikisi işlək). Ətraflı bax
`.planning/2026-09-08-masterai-badges-leaderboard/progress.md`.

## Vizual dizayn yenilənməsi

4-fazalı funksional roadmap tam bitdikdən sonra brainstorming skill-i ilə
hazırlanan dizayn yeniləməsi: `google_fonts` (başlıqlar üçün Nunito,
mətn üçün Inter), `ThemeExtension<AppSubjectColors>` ilə 6 fənn üçün
aksent rəng (mövcud `ColorScheme.fromSeed` struktur rənglərinə
TOXUNULMADAN), `ThemeMode.system` (işıq/tünd rejim), canlı sessiya/ev
tapşırığı həll ekranlarının "sakit əsas + enerjili" gücləndirilməsi
(böyük/qalın düymələr, elastik pop animasiyaları).

**Real bug tapılıb düzəldilib:** tək-iştirakçılı canlı sessiyada
`live_session_runner.py`-nin mövcud davranışı (bütün iştirakçılar cavab
verən kimi DƏRHAL növbəti suala keçid) nəticə ekranının gözlə görünməyəcək
qədər qısa çıxmasına səbəb olurdu (bu, bu sessiyada YARADILAN reqressiya
DEYİL — server məntiqi dəyişdirilmədi). Client-tərəfli minimum-göstərmə
taymeri (2 saniyə) ilə düzəldildi.

**Vəziyyət (2026-09-08):** Phase 1-5 (font, `AppSubjectColors`, tünd
rejim, mövcud ekranlara fənn rəngi tətbiqi, canlı sessiya/həll
ekranlarının enerjili animasiyası + yuxarıdakı bug düzəlişi) real
mühitdə TAM TƏSDİQLƏNDİ. Ətraflı bax
`.planning/2026-09-08-masterai-visual-design/progress.md`.

## İngestion keyfiyyəti (link JS-render) + sual sayı seçimi

Müəllim hər material (PDF/link/şəkil) yükləməsində ÜMUMİ sual sayını
(3-30, defolt 10) təyin edir — `pipeline.generate_quiz` bunu
`target_question_count` kimi qəbul edib chunk-lara görə lazımi
`questions_per_chunk`-ı özü hesablayır, dedup-dan sonra tələb olunan
sayda kəsir (material qısadırsa xəbərdarlıqla az sayla qəbul edir).

Sayt (link) materialının JS-render olunan (SPA) saytlarda oxunması
universal `readyState`+mətn-sabitləşmə gözləməsi ilə yaxşılaşdırıldı,
`--disable-dev-shm-usage` bayrağı əlavə olundu. Sual generasiyasının
sayt UI naviqasiyasından (tab adları, status nişanları, düymələr) sual
düzəltməməsi üçün `_extract_text` `<main>`/`<article>` varsa YALNIZ
ondan mətn çıxarır, sistem prompt-una da açıq təlimat əlavə olundu.

**Vəziyyət (2026-09-08):** Tam uc-uca REAL VPS-də test edilib
(`e-qanun.az` linki) — sual sayı seçimi, link yükləməsi, sual
generasiyası, canlı sessiya, hesabat HAMISI işlədi. Yol boyu VPS-in
Chrome/disk/swap infrastrukturu da düzəldildi (bax aşağı "Dərs: VPS-də
Chrome/Selenium quraşdırma"). Ətraflı bax
`.planning/2026-09-08-masterai-ingestion-question-count/progress.md`.


## Quiz UX yenilənməsi (2026-09-12) — «əsl tədris tətbiqi» hissi

İstifadəçi şikayəti: «sayt əsl education app havası vermir», quizlər
rəngarəng olsun, sayt «AI ilə hazırlanmış kimi görünməsin». Üç səbəb
tapıldı, ikisi ölçüləbilən:

1. **Quiz ekranı dizayn olunmuş komponenti İŞLƏTMİRDİ.** Hər iki ekran
   (canlı sessiya + ev tapşırığı) variantları `btn btn--secondary` ilə
   çəkirdi — ekranda beş bərabər boz düymə. `.option` anatomiyası
   `components.css`-də var idi və YALNIZ açılış səhifəsində işlədilirdi.
2. **Palitra AI-nın standart görünüşü idi:** isti krem fon (`#FAFAF8`) +
   Source Serif başlıq. İndi sərin qrafit + **Archivo**.
3. **Fənn rəngləri istifadəsiz qalırdı** — yalnız kartın 3px kənarında.

Yeniliklər: `quiz-options.js` (hər iki ekran üçün PAYLAŞILAN variant
çəkilişi), A-E üçün beş rəngli hərf nişanı, sual-sual seqment tərəqqisi,
`.verdict` bloku, `.streak` (2+ ardıcıl), `.score-ring`
(`conic-gradient`, kitabxanasız), `.rank` sıralama sətirləri.

**Rəng intizamı qalır:** fənn/variant rəngi YALNIZ məzmunu işarələyir,
düymə rəngi kimi işlədilmir. Qırmızı və yaşıl variant rəngi kimi
İŞLƏDİLMİR — onlar səhv/düzgün siqnallarıdır.

**Şrift mənbədən yoxlandı:** üç namizədin `cmap` cədvəli oxundu —
Figtree-də `Ə` və `ə` YOXDUR (Manrope ilə eyni tələ), Archivo 14/14.

**Brauzer render-i üç qüsur tapdı** (kod testləri tuta bilməzdi): xal
dairəsində faiz mətni halqanın üstünə düşürdü, D variantının qırmızı
rəngi «səhv» siqnalı ilə toqquşurdu, açılış səhifəsində hərf nişanı boz
fonda ağ hərflə görünməz olardı.

**Mövcud testlər üç səhvimi tutdu:** emoji ikon kimi (`✓`/`✗` → sprite
`i-x` əlavə edildi), uzun tire, təyin olunmamış token.

**İkinci iterasiya (eyni gün): yaşıl + sarı + qara.** Mavi tamamilə
getdi (favicon və 17 `theme-color` metası daxil). Üst zolaq QARADIR,
cari səhifə sarı ilə işarələnir. İki semantik toqquşma həll edildi:
«düzgün» brend yaşılının doymuş variantıdır (ayrı yaşıl deyil),
xəbərdarlıq sarıdan NARINCIYA keçdi (sarı indi brend aksentidir), və
«seçildi, gözlənilir» vəziyyəti RƏNGSİZ edildi - yoxsa «seçilmiş» ilə
«düzgün» iki solğun yaşıl olardı. 22 rəng cütünün WCAG kontrastı
hesablanıb, hamısı AA keçir.

**DEPLOY EDİLİB (2026-09-12)** — canlı saytda yoxlanıldı
(`--color-primary: #4A6B4D`).

**Keş dərsi — EYNİ SƏBƏB GÜNDƏ İKİ DƏFƏ:** fayl adı dəyişmirsə,
brauzerdəki köhnə nüsxə qalır; `Cache-Control: no-cache` YALNIZ gələcək
sorğulara təsir edir, əvvəl `expires 7d` ilə keşlənmişə YOX. Səhər
`live.js` faylın adını dəyişməklə həll edildi; dizayn deploy-undan sonra
telefonda köhnə palitra göründü və bu dəfə CSS/JS ünvanlarına `?v=`
əlavə edildi. İki test qoruyur: hər CSS linkinin versiyası var VƏ bütün
səhifələr EYNİ versiyanı işlədir.

**Üçüncü keş yeri gözdən qaçmışdı:** telefonda linki açanda əvvəlcə
MAVİ ekranda M loqosu görünürdü — səbəb CSS deyil, `manifest.json`-dakı
`theme_color` idi (Android PWA açılış ekranını o rəngləyir). İkon,
manifest və og-image ünvanları da versiyalandı.

**Paylaşım şəklində KÖHNƏ MƏTN tapıldı:** `og-banner.svg` «Sinif PIN
ilə qoşulur» yazırdı — PIN axını 2026-09-11-də silinib. Yəni linki
paylaşan hər kəs artıq mövcud olmayan funksiyanı oxuyurdu. Dizayn
dəyişikliyi bunu təsadüfən üzə çıxardı; palitra dəyişməsəydi, mətn
bilinməz müddət yanlış qalacaqdı.

Ətraflı: `docs/superpowers/specs/2026-09-12-masterai-quiz-ux-redesign.md`.

## Veb-first keçidi (2026-09-09) — ƏSAS ARXİTEKTURA DƏYİŞİKLİYİ

Flutter tətbiqi arxivləşdirildi, yerini statik veb sayt tutdu.

**Həlledici səbəb:** Flutter app-ın release imzalama açarı yox idi və
Play Store-a heç vaxt dərc olunmamışdı — yəni **real tələbəyə çatmaq
yolu YOX idi**, bütün testlər tərtibatçının öz emulyatorunda olmuşdu.
Sayt isə link paylaşılan an işləyir. İkinci arqument: plan onsuz da 21
ekranın hamısını yenidən yazmağı nəzərdə tuturdu, ona görə keçidin
əlavə xərci azdır.

**Backend TOXUNULMADI** — `server/` və `pipeline/` dəyişmədi.

### Texniki qaydalar

- **Build addımı yoxdur.** npm, bundler, Flutter SDK — heç biri.
  Fayllar olduğu kimi nginx tərəfindən verilir (`saas_core` naxışı).
- **`tokens.css` yeganə rəng/ölçü mənbəyidir.** Digər CSS fayllarında
  birbaşa hex rəng və ya ölçü yazılmır. `tests/test_web_design_system.py`
  bunu avtomatik yoxlayır.
- **İstifadəçi mətni HEÇ VAXT `innerHTML`-ə verilmir**, yalnız
  `textContent` — çat məzmununu başqa istifadəçilər yazır.
- **Lokal yoxlama üçün server MƏCBURİDİR:** `file://` ilə ES modulları
  brauzer tərəfindən CORS səbəbi ilə bloklanır (real Chromium testi ilə
  təsdiqləndi). `py -m http.server 8123`.

### Bu keçidin gətirdiyi qazanc: frontend indi bu mühitdə icra olunur

Flutter kodunu bu sandbox-da işə salmaq MÜMKÜN DEYİLDİ (SDK yoxdur) —
hər şey istifadəçinin kompüterində yoxlanılırdı. İndi Node 22 ilə JS
testləri, Chromium ilə real render yoxlaması burada aparılır. Bu, dərhal
bir neçə bug tapdı, o cümlədən:

- **`hidden` atributu işləmirdi:** `.notice { display: flex }` brauzerin
  `[hidden] { display: none }` qaydası ilə eyni spesifiklikdədir və
  sonra gəldiyi üçün qalib gəlirdi. Nəticədə boş qırmızı xəta zolaqları
  HƏR səhifədə görünürdü. Nə HTML, nə CSS testi bunu tuta bilməzdi.

### nginx-də iki gizli tələ (testlə bağlanıb)

1. **Yol kökü siyahısı:** statik sayt və API eyni domeni paylaşır.
   Backend-ə yeni ÜST SƏVİYYƏLİ endpoint əlavə edilib
   `deploy/nginx-masterai.conf`-dakı siyahıya yazılmasa, nginx onu
   statik fayl kimi axtarar → 404. `tests/test_nginx_routes.py`.
2. **Regex location prefiksdən üstündür:** `ws` API regex siyahısına
   salınsa `/ws/` bloku heç vaxt işə düşməz, `Upgrade` başlıqları
   ötürülməz və WebSocket handshake-i SÜKUTLA sınar (adi 200 kimi
   görünər).

### Diaqnostika alətləri

```bash
.venv/bin/python -m http.server 8123 --bind 127.0.0.1 --directory web &
.venv/bin/python deploy/diagnostics/check_pages_in_browser.py   # JS xətaları
.venv/bin/python deploy/diagnostics/screenshot_pages.py          # görünüş

# Uc-uca (real backend 8125 + npm i playwright-core lazımdır):
node deploy/diagnostics/chat_join_flow.mjs <müəllim tokeni>        # insan axını
node deploy/diagnostics/live_session_load.mjs <token> 25 <bankId>  # 25 tələbə
node deploy/diagnostics/live_session_resilience.mjs <token> student # bağlantı
node deploy/diagnostics/live_session_resilience.mjs <token> host

# Naviqasiya zolağı (screenshot alətləri onu GÖRMÜR - giriş tələb edir):
.venv/bin/python -m http.server 8123 --bind 127.0.0.1   # masterai/ KÖKÜNDƏN
# sonra: http://127.0.0.1:8123/deploy/diagnostics/nav-bar-preview.html
```

**`npm i playwright-core` repoya girmir** — `.gitignore`-dadır.
Skriptlər `createRequire(cwd)` ilə paketi istənilən qovluqdan tapır,
yəni «build addımı yoxdur» qaydası pozulmur.

## Giriş formatları (pipeline)

Sistemimiz üç növ materialı dəstəkləyir:
- **Sayt linki** — BeautifulSoup/Selenium scraping
- **PDF** — pypdf ilə mətn çıxarılması
- **Şəkil** — pytesseract OCR

## Bilinən risklər (production-dan əvvəl həll edilməli)

- **WebSocket JWT query param-da (`?token=...`)** — brauzer WebSocket
  API-si custom header dəstəkləmədiyi üçün belə edilib.
  **YARIMÇIQ HƏLL EDİLİB (2026-09-10):** jurnal sızması bağlandı
  (`server/log_redaction.py` — `token`/`ticket`/`api_key`/`Bearer`/
  `X-Admin-Key` dəyərləri `***` ilə əvəzlənir). Real yoxlama HƏR İKİ
  icra yolunda aparıldı: plain uvicorn VƏ production-la eyni
  `gunicorn -k uvicorn.workers.UvicornWorker` — hər ikisində jurnalda
  `token=***`, tam token 0 dəfə.
  **✅ BAĞLANDI (2026-10-31): JWT artıq URL-də getmir.** Brauzer hər
  qoşulmadan (yenidən qoşulma daxil) əvvəl `POST /auth/ws-ticket`
  (Bearer başlığı ilə) birdəfəlik ticket alır və URL-ə `?ticket=` yazır
  (`server/ws_ticket.py`: 60 saniyə, qoşulan kimi silinir, proses
  yaddaşında - `-w 1` buna görə də vacibdir, restartda client yenisini
  alır). `ReconnectingSocket.url` Promise qaytara bilir; ticket sorğusu
  401/402/403 verərsə yenidən cəhd YOXDUR, şəbəkə xətasında backoff.
  PIN səhifəsində ticket alınmasa tələbə qonaq kimi qoşulur. Ticket
  göndərilibsə yalnız o yoxlanır (səhv ticket + keçərli token = rədd).
  **Keçid dövrü:** köhnə `?token=` hələ qəbul olunur (keşdə köhnə JS,
  `attack_check.py`, yük skriptləri) - bir neçə həftədən sonra
  `_ws_user_id`-dən silinməlidir. Brauzerdə real backend ilə sınanıb:
  iki qoşulma iki fərqli ticket, URL-də `eyJ` yoxdur.
  **Dərs (filtri yazarkən çıxdı):** filtri root HANDLER-inə qoşmaq
  İŞLƏMİR — `uvicorn.access` üçün `propagate=False`-dur və
  `UvicornWorker` onun `handlers`-ini əvəz edir. Filtr LOGGER-ə
  qoşulmalıdır; 12 vahid test keçsə də real icra bunu açdı.
- ~~`_notify_admin_webhook()` real production-da hələ sınanmayıb~~ —
  **✅ TƏSDİQLƏNDİ (2026-09-03):** Flutter app-ın real mühit testində
  (qrup çatına sayt linki yükləndi, emal uğursuz oldu — bax aşağıdakı
  "Dərs: real material uğursuzluğu" bölməsi) backend real şəkildə
  `_notify_admin_webhook()`-u çağırdı və Telegram-a bildiriş REAL
  gəldi (istifadəçi təsdiqlədi). Uc-uca zəncir (backend material
  emalı → n8n webhook → Telegram) indi tam real şəraitdə yoxlanılıb.

## Dərs: təkrarlanan iştirakçı — hər WS bağlantısı yeni sətir yazırdı (2026-09-12)

Real dərsdə tapıldı. Tələbə A sessiyaya qoşuldu, səhifəni bir neçə
dəfə yenilədi. Bazada:

```
sessiya #31: chat=5 yaradan=2 status=active
  iştirakçı: Tələbə A | user_id: 5 | 07:02:48
  iştirakçı: Tələbə A | user_id: 5 | 07:03:02
  iştirakçı: Tələbə A | user_id: 5 | 07:04:15
```

Üç sətir — jurnaldakı üç `[accepted]` `/play` bağlantısı ilə dəqiq
üst-üstə düşür. `add_participant` sadə `INSERT` idi və `/play`
soketinin HƏR açılışında çağırılırdı.

**Zərər üç yerdədir:**
1. Sessiya hesabatındakı sıralama (`rankings`) `participant_id` ilə
   qurulur — bir adam üç sətirlə, balı üç yerə bölünmüş görünür.
2. Tələbə qayıdanda cavab sayı YENİ sətirdə sıfır olduğu üçün yenidən
   0-cı sualdan başlayır.
3. Host siyahısı `participant_joined` hadisələrini `concat` edir —
   ekranda eyni ad təkrarlanır.

Liderlik lövhəsi **təsirlənmir**: `chat_scores_by_user` `user_id` üzrə
qruplaşdırır, yəni təkrarlar onsuz da birləşir.

**Düzəliş:** `add_participant` artıq TAP-VƏ-YA-YARATdır — (sessiya,
istifadəçi) cütü üçün bir sətir; `joined_at` ilk qoşulmanı saxlayır,
`display_name` cari ada yenilənir. `join_session` təkrar qoşulmada
host-a hadisə GÖNDƏRMİR. Mövcud korlanmış sətirlər üçün ayrıca təmir
skripti var (aşağı).

**Niyə əvvəl tutulmadı — iki ayrı səbəb:**

- **Diaqnostika ekrandan oxuyurdu.** `live_session_resilience.mjs`
  iştirakçı adlarını `console.log` edirdi, heç nə yoxlamırdı; insan
  siyahıya baxıb «iki nəfər, təmiz» demişdi. İndi skript təkrarı özü
  tutur və tapsa sıfırdan fərqli kodla çıxır.
- **Testlərdə `user_id` əhəmiyyətsiz sabit idi.** Fixture-lar Əli,
  Vəli və Səbinəyə EYNİ `user_id=1` verirdi — üç ayrı adam bir hesabla.
  Belə fixture ilə «eyni istifadəçi iki dəfə qoşulur» ssenarisi heç
  vaxt yaranmırdı. Düzəlişdən sonra 8 test dərhal sındı; hamısı
  fixture səhvi idi, davranış yox.

**Təmir skripti (canlı dataya toxunur, ƏL İLƏ işlədilir):**

```bash
python3 deploy/repair_duplicate_participants.py live_sessions.db          # göstər
python3 deploy/repair_duplicate_participants.py live_sessions.db --apply  # yaz
```

Ən erkən sətir qalır, qalanların cavabları ona köçür, eyni sual iki
sətirdə cavablanıbsa İLK cavab saxlanılır, `user_id IS NULL` (köhnə
anonim PIN) sətirlərə TOXUNULMUR. Bitmiş sessiyanın SAXLANMIŞ hesabatı
birləşmədən sonra köhnəlir (sıralama silinmiş `participant_id`-lərə
istinad edir) — `--recompute-reports question_sets.db` onu yenidən
hesablayır; bu addım venv tələb edir, çünki `question_set_store`
`pipeline.models`-u idxal edir. **Avtomatik miqrasiya QƏSDƏN edilmədi:** birləşdirməni geri
qaytarmaq yalnız backup-dan mümkündür, servis start-ında sükutla
işləməməlidir. 15 test (`tests/test_repair_duplicate_participants.py`), CLI-nin özü
subprocess kimi də sınanır.

**Skriptin özü real istifadədə İKİ dəfə sındı** — hər ikisi eyni kök
səbəbdən: skript yalnız import edilərək sınanmışdı.
1. Birbaşa icrada `sys.path[0]` `deploy/` olur → `No module named
   'server'`. pytest `pythonpath = ["."]` ilə işlədiyi üçün görmürdü.
2. Birləşmə yazıldıqdan sonra ikinci icrada baza artıq TƏMİZ olur,
   skript «təkrar yoxdur» deyib erkən çıxır və köhnəlmiş hesabata
   ÇATMIR. `--sessions 31` bunun üçün əlavə edildi.

**PRODUKSİYADA TƏTBİQ EDİLDİ (2026-09-12), nəticə BAZADAN yoxlanıldı:**

| Yoxlama | Əvvəl | Sonra |
|---|---|---|
| Sessiya #31 iştirakçı sətri | 3 (id 20, 21, 22) | 1 (id 20) |
| Cavab | 10 (5 real + 5 təkrar) | 5 |
| Hesabat sıralaması | üç eyni ad, bölünmüş bal | bir tələbə, 1/5 |

Saxlanılan sətrin `joined_at`-i ilk qoşulmadır (07:02:48). Backup:
`/root/backup-live-2026-09-12-0827.db`. Servis restart edilib, yəni
tap-və-ya-yarat davranışı canlıdır.

**HƏLƏ TƏSDİQLƏNMƏYƏN:** real telefonda «bir sual cavabla → səhifəni
yenilə → müəllim ekranında bax» addımı. Baza və jurnal düzəlişi
sübut edir, EKRANDA nə göründüyünü isə yalnız insan təsdiq edə bilər
(bu dərsin əsas dərsi məhz budur — ekran və baza ayrı şeylərdir).

## Dərs: görünüş seçimi bir səhifənin içində qalmışdı (2026-09-12)

İstifadəçi profildən tünd rejim seçirdi, başqa bölməyə keçən kimi ekran
yenidən işıqlı olurdu. Seçim İTMİRDİ — `localStorage`-a düzgün yazılırdı;
sadəcə **digər səhifələr onu oxumurdu**, çünki bütün tema məntiqi
`profil.html`-in içindəki inline skriptdə yazılmışdı.

Bu, layihədə təkrarlanan naxışdır: ümumi davranış bir səhifənin içinə
yazılanda qalan səhifələr ondan xəbərsiz qalır (eyni səbəbdən əvvəl
cavab variantlarının çəkilişi iki ekranda ayrı yazılmışdı).

**Həll iki hissədir və bu ayrılıq qəsdəndir:**
1. `assets/js/theme.js` — paylaşılan modul (oxu/yaz/tətbiq et),
   9 Node testi ilə örtülü: yararsız dəyər, bloklanmış yaddaş
   (Safari gizli rejimi), «cihaza uyğun» seçimində atributun SİLİNMƏSİ.
2. Hər səhifənin `<head>`-ində **kiçik inline skript** — temanı ilk
   boyamadan ƏVVƏL tətbiq edir. Modul kimi yüklənsə, brauzer əvvəlcə
   işıqlı ekranı çəkər, sonra tündə keçər: hər keçiddə ağ sıçrayış.

`TestThemeBootstrap` hər səhifədə bunun varlığını yoxlayır — yeni səhifə
onu unuda bilməz.

**Yan tapıntı:** profil ekranında hansı seçimin aktiv olduğu HEÇ YERDƏ
görünmürdü, istifadəçi öz seçimini yalnız ekranın rəngindən təxmin
edirdi. İndi aktiv düymə işarələnir (`aria-pressed` + vizual vəziyyət).

Real brauzerdə yoxlanılıb: tünd seçimi beş fərqli səhifədə qalır
(`data-theme=dark`, fon `rgb(14,17,12)`), «cihaza uyğun» isə atributu
silir.

## Dərs: bütün Store sinifləri `threading.Lock`/`RLock` işlədir

`sqlite3.connect(path, check_same_thread=False)` YALNIZ Python-un thread-
yoxlamasını söndürür, bağlantını thread-safe ETMİR (bax
`server/user_store.py` və digər Store-ların modul qeydi). Bu, real
WebSocket inteqrasiya testində (2 istifadəçi eyni anda cavablayır) sqlite
korlanmasına (`OperationalError: cannot commit`) səbəb oldu — real
tək-prosesli `uvicorn` deploy-unda bu problem YOXDUR (təsdiqlənib, bax
`.planning/2026-09-02-masterai-quiz-orchestration/`), amma çoxlu-thread
test mühitlərində (Starlette `TestClient`-in hər WebSocket bağlantısını
ayrı OS thread-ində işlətməsi) və gələcək `--workers`/çoxlu-thread
ssenarilərində qorunmaq üçün **hər yeni Store sinfi də daxili kilid
işlətməlidir** (nested public-metod çağırışı varsa `RLock`, yoxdursa
sadə `Lock`).

## Dərs: real deploy zamanı rast gəlinən tələlər (VPS-ə aid, kod problemi deyil)

1. **VPS-dəki `/opt/pr-agent/repo` checkout-u `main` branch-indədir** —
   bizim işimiz `claude/ai-engineering-monthly-project-g5cg2y`-dadır.
   `git pull` sükutla `main`-i yeniləyir, `masterai/` görünmür. Deploy-dan
   əvvəl HƏMİŞƏ `git checkout claude/ai-engineering-monthly-project-g5cg2y`
   (və ya işlənən branch) yoxla.
2. **`ufw` yalnız `22`+`443` icazə verirdi, `80` YOX idi** — certbot-un
   HTTP-01 doğrulaması (`/.well-known/acme-challenge/...`) port 80
   tələb edir, "Timeout during connect (likely firewall problem)" xətası
   verdi. Həlli: `ufw allow 80/tcp`. Digər `prdostu.com` alt-domenləri
   üçün də bu VPS-də eyni yoxlama edilməlidir.
3. **n8n MCP-nin credential yaratma aləti YOXDUR** (təhlükəsizlik
   səbəbindən) — `httpHeaderAuth` kimi kredensiallar yalnız n8n UI-dan
   əl ilə yaradıla bilər, sonra `update_workflow`-un `setNodeCredential`
   əməliyyatı ilə node-a bağlanır. UI-da "Name" sahəsi HEADER ADI-dır
   (məs. `X-Admin-Key`), kredensialın öz adı ayrı sahədir (başlıq) —
   qarışdırılması asandır.
4. **Bu VPS-in DigitalOcean abunəliyi bitib deaktiv olsa, BEŞ şey eyni
   anda düşür** — masterai, dildostu-live, masternr1 (aktiv pilot!),
   n8n VƏ **mediapulse.az** (`saas_core/`, `gunicorn`+`pr-agent`,
   `/opt/saas_core/`), hamısı `<SERVER_IP>`-u paylaşır.
   **2026-09-10 düzəlişi:** bu bənd əvvəl "DÖRD" yazırdı və mediapulse-u
   sadalamırdı — halbuki `saas_core/CLAUDE.md` onun da eyni serverdə
   olduğunu göstərir. Bu, risk qiymətləndirməsini dəyişir: mediapulse-un
   aktiv müştərisi dövlət qurumudur, yəni bu maşında disk dolması
   və ya abunəlik kəsilməsi dövlət qurumu müştərisi olan sistemi də çökdürür. Real hadisə: abunəlik bitdi,
   VPS tam əlçatmaz oldu (SSH/HTTPS/ping — HAMISI timeout), Flutter
   app-da real telefonda "Bağlantı xətası" bununla izah olundu (kod
   bug-ı DEYİL). Bu VPS-in abunəlik/ödəniş statusu digər layihələrdən
   asılı olmayaraq mütəmadi yoxlanılmalıdır — bir hesabın bitməsi üç
   layihəni birdən öldürür.
5. **`tesseract-ocr` VPS-də quraşdırılmayıb** — real telefonda şəkil
   materialı yükləndikdə "Material emalı uğursuz oldu: tesseract is
   not installed or it's not in your PATH" xətası verdi (`pytesseract`
   sistemdə `tesseract` binarını axtarır, Python paketi kifayət etmir).
   Həlli: `apt install -y tesseract-ocr` (servisi restart etmək lazım
   deyil, hər çağırışda binar yenidən axtarılır). `requirements.txt`-də
   bu sistem asılılığı qeyd olunmayıb — gələcək VPS-lərdə deploy
   skriptinə (`deploy_on_droplet.sh`) əlavə edilməlidir.
6. **VPS-in diski (10GB) çox kiçikdir, `tesseract-ocr`-un eyni növ
   boşluğu Chrome/Selenium üçün də təkrarlandı, amma qat-qat ağır
   nəticələrlə (2026-09-08):** JS-render (link ingestion) düzəlişini
   real sınayanda VPS-də Chrome/chromedriver ÜMUMİYYƏTLƏ yox olduğu
   üzə çıxdı. Quraşdırma cəhdi zamanı VPS-in diski onsuz da demək olar
   TAM dolu idi (8.7G/8.7G) — `journalctl` tək başına 876M tuturdu.
   Bu zaman əlavə edilən 2GB-lıq ehtiyat swap fayl diski TAM doldurub
   `masterai` servisini ÇÖKDÜRDÜ (crash-loop, "No usable temporary
   directory found"). Sonra snap-paketli `chromium-browser` "session
   not created: DevToolsActivePort file doesn't exist" verdi (snap-ın
   sərt AppArmor confinement-i /tmp-ə tam çıxışı bloklayır,
   `--disable-dev-shm-usage` bunu HƏLL ETMİR) — snap chromium silinib
   Google Chrome-un rəsmi `.deb` paketi qoyuldu (bu da X11/GL asılılıq
   zənciri ilə diski yenidən doldurub `dpkg` xətası verdi, `apt clean`
   + `apt --fix-broken install` ilə tamamlandı). **Hazırkı sabit
   vəziyyət:** `/usr/bin/google-chrome` quraşdırılıb, jurnal ölçüsü
   `SystemMaxUse=150M` ilə məhdudlaşdırılıb, VPS-in ehtiyat swap-ı
   YOXDUR (yalnız əvvəlcədən mövcud `/swapfile`, 1.1G). Disk daim
   ~90%+ dolu qalır — **gələcəkdə bu VPS-də hər hansı `apt install`
   əməliyyatından ƏVVƏL mütləq `df -h /` yoxlanmalıdır**, əks halda
   eyni səbəbdən masternr1 (aktiv pilot!) daxil bütün servislər risk
   altına düşür.
   **Runbook: `deploy/VPS_MAINTENANCE.md`** — ölçmə skripti
   (`deploy/vps_disk_report.sh`, heç nə silmir), üç təbəqəli təmizlik
   (təhlükəsiz keş → qərar tələb edən backup → YALNIZ restartdan sonra
   `apt autoremove`), restart pəncərəsi və pre-flight. Restartın ən
   böyük riski `systemctl is-enabled`-dir: `disabled` servis qalxmır və
   HEÇ BİR xəta vermir.

## Təsdiq: Claude fallback-ı real emalda işləyir (2026-09-10)

Günlərdir açıq qalan sual bağlandı. Canlı saytdan yaradılmış sual
bankının emalında jurnal göstərdi:

```
3 llm_failed provider=groq
3 llm_ok     provider=claude
7 llm_ok     provider=groq
```

Groq 10 chunk-dan 3-ündə sındı və hər üçünü Claude götürdü.
`llm_all_failed` YOXDUR — heç bir chunk itmədi. Yəni
`complete_with_fallback` zənciri production-da real yüklə işləyir.

**Bunu görmək üçün əvvəlcə jurnal konfiqurasiyası düzəldilməli idi**
(bax aşağı): `llm_ok` INFO səviyyəsindədir və layihədə heç bir
`logging.basicConfig` olmadığı üçün root logger WARNING-də qalırdı —
uğursuzluqlar görünürdü, uğurlar YOX. Aylarla "Claude işləyirmi?"
sualının cavabsız qalmasının səbəbi bu idi.

Eyni emal veb tərəfin də uc-uca sübutu oldu: giriş → forma → multipart
yükləmə → fon emalı → 10 saniyəlik avtomatik yenilənmə → "Hazırdır".

## Dərs: Selenium keşi diski yeyir (2026-09-10)

Link ingestion (JS-render) işə düşəndən sonra `/root/.cache/selenium`
**845 MB**-a çatmışdı — Selenium Manager hər işə düşəndə brauzer/driver
versiyalarını yükləyib keşləyir və köhnələri özü təmizləmir.

Bu, 8.65 GB-lıq, beş servis daşıyan maşında ciddi problemdir: disk 98%-ə
çatmışdı və deploy bloklanmışdı. Silmək təhlükəsizdir (keşdir, özü
yenidən yaranır), amma **yenidən böyüyəcək**.

```bash
du -sh /root/.cache/*        # ölç
rm -rf /root/.cache/selenium # təmizlə (növbəti emal driver-i yenidən yükləyər)
```

Mütəmadi yoxlanmalıdır. Kök həll diskin böyüdülməsidir.

## İcazə xəritəsi (2026-09-10-da tam yoxlanılıb)

`/live/*`-da beş endpoint qapısız tapıldıqdan sonra BÜTÜN marşrutlar
bir-bir yoxlandı. Hazırkı vəziyyət:

| Qapı | Say | Nümunə |
|---|---|---|
| Qəsdən açıq | 2 | `POST /auth/register`, `POST /auth/login` |
| Yalnız giriş + gövdədə üzvlük/sahiblik | 22 | `/chats/*`, `/homework/*`, `/history/me` |
| Müəllim (asılılıq) | 10 | bütün `/live/*` |
| Müəllim (sətiriçi) | 2 | `POST /homework/assignments`, `GET /history/student/{id}` |
| Admin | 4 | `/admin/*` (ikisi API açarı, biri `is_admin`) |
| WebSocket (öz məntiqi) | 3 | `/ws/chat/*`, `/ws/live/*` |

**Ayrıca yoxlanılıb (ən riskli olanlar):**
`POST /homework/attempts/{id}/answer` → `attempt["student_id"] != user["id"]`
ilə 403 verir (başqasının cəhdini cavablamaq mümkün deyil);
`POST /chats/{id}/quiz/start` → yalnız materialı yükləyən başlada bilir;
çat endpointləri `member_ids` ilə üzvlüyü yoxlayır.

**Kurs sərhədi (2026-09-29):** `tests/server/test_course_boundary.py` yol,
sorğu VƏ gövdə ilə ID/kod/e-poçt qəbul edən HƏR marşrutu marşrut cədvəlindən
tapır; hər biri başqa kursun obyektinə **404** qaytarmalıdır. Yeni belə
endpoint yazanda həmin fayldakı `CASES`-ə hal əlavə et — əks halda test
qırmızı olur. Köməkçilər: `_chat_in_course`, `_question_set_in_course`,
`_question_in_course`, `_assignment_in_course`, `_session_course_id` (`app.py`).

**`tests/server/test_endpoint_guards.py`** bu xəritəni qoruyur: hər yeni
marşrut ya qapıdan keçməli, ya da SƏBƏBİ ilə `PUBLIC_ROUTES`-a
yazılmalıdır. Test qapını müvəqqəti çıxarmaqla real olaraq sınanıb —
`GET /badges/me` dərhal tutuldu.

**API sənədləşməsi BAĞLIDIR (2026-09-30):** `api.` domeni hər yolu backend-ə
ötürür, ona görə FastAPI-nin `/docs`, `/redoc`, `/openapi.json`-u hamıya
bütün API xəritəsini (sahib paneli daxil) verirdi. `test_api_docs_hidden.py`
qoruyur — lokal sınaq üçün lazım olsa, müvəqqəti açıb geri bağla.

**İşləyən serverə hücum yoxlaması:** `deploy/diagnostics/attack_check.py`
(`public` — produksiya, anonim; `seed`+`full` — lokal, iki kurs). Kurs
lisenziyası deploy-u: `deploy/RUNBOOK_kurs_lisenziyasi.md` (miqrasiya əvvəl
SURƏTDƏ: `deploy/migration_rehearsal.py`; nginx canlı faylı üstünə YAZILMIR).

## Dərs: üç bug yalnız BRAUZER RENDER-i ilə tapıldı (2026-09-10)

Veb səhifələrin nə pytest, nə pyflakes tuta bilmədiyi üç real səhvi
Chromium-da render etməklə tapıldı. Naxış eynidir: **kod işləyir, amma
ekranda səhv şey görünür.**

1. **Nişan ikonu adı mətn kimi çap olunurdu.** `nailiyyetler.html`
   `state__icon` div-inə `badge.icon`-u `textContent` kimi yazırdı,
   yəni ekranda `seedling`, `school`, `bolt` sözləri nəhəng hərflərlə
   görünürdü. Sprite (`assets/icons.svg`) bu ikonları onsuz da
   saxlayırdı — sadəcə JS ona bağlanmamışdı.
   → İndi `TestBadgeCatalogContract` hər nişan ikonunun sprite-da
   mövcud olduğunu VƏ ekranın ikonu çəkdiyini yoxlayır.

2. **Sabit `width` telefonda üfüqi sürüşmə yaradırdı.** `giris`,
   `qeydiyyat` və `qosul` səhifələri `style="width: var(--width-form)"`
   (420px) yazırdı; 390px-lik telefonda səhifə yana sürüşürdü.
   Qoşulma ekranı isə MƏHZ telefonda işlədilir. (`qosul` səhifəsi
   sonradan silindi, qayda qalır — `sessiya.html` də telefondadır.)
   → `.form-shell` (`width:100%` + `max-width`) və
   `TestMobileWidthDiscipline`.

3. **Geri bildirim yalnız hərfi göstərirdi.** «Düzgün cavab: B» —
   variantlar isə artıq ekranda deyildi. Tələbə B-nin nə olduğunu
   xatırlamalı idi, yəni səhv cavabdan öyrənmə İMKANI YOX idi.
   → `answer-feedback.js`, hər iki ekran (ev tapşırığı + canlı sessiya)
   üçün eyni mətn.

**Alət:** `deploy/diagnostics/`-dəki skriptlərə əlavə olaraq bu
sessiyada Playwright ilə üfüqi sürüşmə ölçüsü (`scrollWidth` vs
`clientWidth`) və mock API ilə DOLU məzmun render-i işlədildi.

**Xəbərdarlıq — mock real modeldən yazılmalıdır.** Bu sessiyada İKİ
dəfə mock-un özü səhv oldu və mövcud olmayan «bug» göstərdi: bir dəfə
ev tapşırığı statusları ingiliscə uydurulmuşdu (real API onsuz da
Azərbaycanca qaytarır), bir dəfə istifadəçi `name` sahəsi ilə
saxlanılmışdı (real `UserInfo` `display_name` işlədir). Mock məlumatı
HƏMİŞƏ `server/models.py`-dən yoxlanmalıdır.

## Dərs: statik fayllar `scp` ilə köçürüləndə nginx 403 verir (2026-09-10)

İlk veb deploy-da fayllar köçdü, `nginx -t` keçdi, API 200 qaytardı,
amma sayt **403** verdi. Səbəb: `scp` qovluğu `drwx------` (700) ilə
yaradır — `scp` root adından işləyir, `nginx` isə `www-data` kimi.
nginx qovluğa girə bilmir.

nginx xəta jurnalı bunu birbaşa deyirdi:
`"/opt/masterai-web/index.html" is forbidden (13: Permission denied)`

Həlli: `chmod -R a+rX /opt/masterai-web` — fayllara oxuma, YALNIZ
qovluqlara icra icazəsi (böyük `X` məhz bunu edir). `deploy_web.ps1`-ə
əlavə olundu.

**Bu hadisə deploy skriptinin healthcheck addımının dəyərini göstərdi:**
köçürmə uğurlu görünürdü, sınıqlığı yalnız canlı ünvandan yoxlama tapdı.

## Dərs: real material uğursuzluğu — Wikipedia `requests`-in defolt User-Agent-ini bloklayır

Flutter app-ın real emulyator (Android Studio AVD) testində qrup çatına
sayt linki (`az.wikipedia.org`) yükləndi, backend "Sayt yüklənmədi" ilə
uğursuz oldu. VPS-də birbaşa reproduksiya edildi:
`requests.get(url)` (heç bir header-siz) → **403**, eyni sorğu brauzer
`User-Agent`-i ilə → **200**. Kök səbəb: Wikimedia `python-requests/...`
kimi bot-görünüşlü UA-ları rədd edir. `pipeline/ingestion/web_extractor.py`-da
`_download_static()`-a sabit brauzer `User-Agent` header-i əlavə olundu
(test: `test_download_static_sends_browser_user_agent`, 264 test).
**Bu, "mənbədən yoxla" prinsipinin daha bir nümunəsidir** — pytest-in
mock-lanmış fixture-ları bunu görə bilməzdi, yalnız real bir saytla real
şəbəkə sorğusu tapdı. Eyni zamanda bu hadisə "Bilinən risklər"dəki
`_notify_admin_webhook()` sınağını da real təsdiqlədi (Telegram-a real
bildiriş gəldi).

## Dərs: Groq `llama-3.3-70b-versatile` modelini dayandırıb

Wikipedia fetch düzəlişindən (yuxarı bax) sonra material emalı yenə uğursuz
oldu, amma fərqli xəta ilə: "Kifayət qədər keyfiyyətli sual alınmadı
(0 < 3)". VPS-də birbaşa reproduksiya: `complete_with_fallback()` çağırışı
Groq-dan **404 model_not_found** aldı (`llama-3.3-70b-versatile` artıq
mövcud deyil), Ollama fallback-ı da VPS-də quraşdırılmadığı üçün (gözlənilən
— yalnız lokal) uğursuz oldu, `claude` provider-i isə heç konfiqurasiya
olunmayıb (`ANTHROPIC_API_KEY` yoxdur) — nəticədə bütün provider-lər
uğursuz oldu. `client.models.list()` ilə hesabın canlı model siyahısı
sorğulandı (sənəd yox, HƏQİQİ API cavabı) — `llama-3.3-70b-versatile`
siyahıda YOXDUR, Groq artıq əsasən `openai/gpt-oss-*`, `qwen/*` modellərini
saxlayır. `pipeline/providers.py`-də defolt `GROQ_MODEL`
`openai/gpt-oss-120b`-yə dəyişdirildi (`.env.example` də yeniləndi).
**Diqqət: `dildostu/server/dildostu_server/providers.py`-də də eyni
köhnəlmiş defolt var** (bu tapşırığın əhatəsindən kənar saxlanıldı, ayrıca
düzəldilməlidir). Bu, "mənbədən yoxla" prinsipinin daha bir nümunəsidir —
LLM provider-lərin model kataloqu vaxtaşırı dəyişir, kodda sabit yazılmış
model adı sükutla köhnəlib sınmaya bilər; pytest mock-ları bunu görə
bilməz, yalnız real API çağırışı aşkar edir.

## Dərs: Flutter app SDK-sız yazıldı, sonra istifadəçinin real mühitində sınandı

`app/` bu sandbox-da (Flutter SDK YOXDUR) yazılıb, sonra istifadəçinin
Windows mühitində (`flutter pub get`/`analyze`/`test`) REAL yoxlanıldı.
Özünü-nəzərdən keçirmədə (SDK-sız) 2 bug, real icrada isə 3 ƏLAVƏ bug
tapılıb düzəldilib — cəmi 5:

**SDK-sız özünü-nəzərdən keçirmədə tapılan (2):**
1. Dart string interpolasiyası: `'($resp.statusCode)'` `resp`-i
   `toString()`-lə çap edib sonra hərfi ".statusCode)" yazardı —
   property access `${}` tələb edir, bare `$` yalnız sadə
   identifikatorlar üçündür.
2. Quiz sual kartının "bağlıdır" statusu yalnız lokal tap-i izləyirdi —
   çat yenidən açılanda artıq nəticəsi gəlmiş (`QuizResultItem`) sual
   kartı hələ aktiv görünüb toxunanda backend-in `AlreadyAnswered`
   xətası alınırdı.

**İstifadəçinin real mühitində (`flutter pub get`/`analyze`/`test`) tapılan (3):**
3. **`flutter pub get`:** `flutter_secure_storage ^11` (`win32 ^6.0.1`)
   və `file_picker ^10.1.2` (`win32 ^5.9.0`) versiya toqquşması —
   `file_picker: ^12.2.0`-a yüksəldildi.
4. **`flutter analyze`:** `file_picker` 10→12 yüksəldilməsi API-ni
   dəyişmişdi — `FilePicker.platform` artıq YOXDUR, statik metodlar
   birbaşa `FilePicker`-dədir (`FilePicker.pickFile(...)`).
5. **`flutter test`:** iki ayrı problem —
   a) `Building native assets for package:objective_c failed` (boşluqlu
      Windows yolu hook script-ini qırır) — `dildostu/app/pubspec.yaml`-da
      ARTIQ HƏLL EDİLMİŞ eyni problem, eyni `dependency_overrides`
      (`path_provider_android: 2.2.23`, `path_provider_foundation: 2.4.4`)
      tətbiq edildi;
   b) `http.Response(String, int)` konstruktorunun `encoding` adlı
      parametri YOXDUR (mənim ilk düzəlişim — `encoding: utf8` — buna görə
      compile xətası verdi, istifadəçinin real paket mənbəyini
      göstərməsi ilə üzə çıxdı). Kodlaşdırma daxili olaraq `headers`-dəki
      `content-type`-dan törədilir: `application/json` olsa avtomatik
      utf8, əks halda (header göndərilməsə də) defolt **latin1** —
      Azərbaycan hərfli test fikstürləri (`'Əli'`) sükutla xəta atırdı,
      bu da client kodunun geniş `catch (_)`-i tərəfindən "şəbəkə xətası"
      kimi gizlənirdi. Doğru həlli: `http.Response(body, code, headers:
      {'content-type': 'application/json'})`.

**Vəziyyət:** `flutter analyze` — "No issues found!" (təsdiqlənib).
`flutter test` — **26 test, hamısı keçdi** (təsdiqlənib, düzəliş 5b-dən
sonra). İlk addım (yeni Flutter işi başlayanda) həmişə: `cd app &&
flutter pub get && flutter analyze && flutter test` (bax
`app/README.md`) — bu 5 bug SDK olmadan tapıla BİLMƏZDİ, "mənbədən
yoxla" prinsipinin canlı nümunəsidir (ilk səhv düzəliş də daxil
olmaqla — mən özüm yoxlamadan güman etdim, istifadəçinin real paket
mənbəyini göstərməsi ilə düzəldi).

## Dərs: veb host konsolunda CORS unudulmuşdu — backend HEÇ VAXT brauzerdən çağırılmamışdı

Faza 4-ün (Canlı Sinif Sessiyası, host konsolu) real brauzer testində
(`flutter run -d chrome`, istifadəçinin real Windows mühitində) giriş
formasında "Bağlantı xətası" alındı, baxmayaraq ki eyni backend mobil
tərəfdən (`flutter run` Android emulyator/cihaz) aylardır problemsiz
işləyir. Kök səbəb: `server/app.py`-də HEÇ VAXT `CORSMiddleware`
qurulmayıb — mobil HTTP client-i brauzerin same-origin siyasətinə tabe
deyil, ona görə bu problem indiyə qədər ÜZƏ ÇIXMAMIŞDI (bütün əvvəlki 341
test və real mobil test bunu görə bilməzdi). `localhost:...`-dan
`https://masterai.prdostu.com`-a `fetch`/`XMLHttpRequest` (Flutter
`http` paketinin veb tərəfi bunları işlədir) cross-origin sayılır,
server `Access-Control-Allow-Origin` header-i qaytarmadığı üçün brauzer
cavabı client koduna çatdırmır — bu da bizim `ApiException`-ın geniş
`catch (_)`-i tərəfindən "şəbəkə xətası" kimi göstərilir (eyni
gizlətmə naxışı `dildostu` UA-403 dərsində də olub).

Həll: `app.add_middleware(CORSMiddleware, allow_origins=["*"],
allow_credentials=False, allow_methods=["*"], allow_headers=["*"])`
əlavə edildi (`allow_credentials=False` MƏCBURİDİR —
`allow_origins=["*"]` ilə `True` uyğun gəlmir, üstəlik auth Bearer
header-lə aparılır, cookie/credential yoxdur, ona görə wildcard
təhlükəsizdir). Testlər: `TestCors` (`tests/server/test_app.py`) —
adi sorğuda `access-control-allow-origin: *` VƏ preflight (`OPTIONS` +
`Access-Control-Request-Method`) sorğusunun 200 qaytardığını yoxlayır
(343/343 test keçir). **Bu, "mənbədən yoxla" prinsipinin daha bir
nümunəsidir** — CORS SƏLƏHLƏNMƏSİ yalnız real brauzerdə, real
cross-origin sorğu ilə üzə çıxır, pytest-in `TestClient`-i (server
prosesinin daxilindən çağırdığı üçün) və mobil `flutter run` bunu
GÖRƏ BİLMƏZ. **Diqqət:** bu düzəliş hələ VPS-ə deploy EDİLMƏYİB
(`git pull` + `systemctl restart masterai` lazımdır) — deploy-dan sonra
Chrome-da yenidən sınanmalıdır.

## Qeyd

Ad seçimi ilə bağlı: repoda `masternr1/` (Master NR 1 tədris mərkəzi üçün AI
müştəri köməkçisi) mövcuddur — fərqli məhsuldur, adların oxşarlığına diqqət et.

## Quiz nəticələri → Google Sheet (2026-12-07)

Sessiya bitəndə (`_finish_session_if_ready`) `server/sheet_export.py` hesabatı Google Apps Script veb-tətbiqinə POST edir
(`RESULTS_SHEET_WEBHOOK_URL`, `RESULTS_SHEET_SECRET`; boşdursa heç nə). Fonda işləyir, xəta sessiyanı dayandırmır. Google açarı serverdə YOXDUR.
Tələbə-sətir uyğunlaşdırması `deploy/sheets/results_webapp.gs`-dədir (ə/e, ı/i, söz sırası fərqi; «Rüfət Məmmədov 1/2» kimi eyni adlılar adın sonundakı nömrə ilə);
tanınmayan ad və cədvəldə olmayan tarix «Tanınmadı» vərəqinə düşür. Cədvəl: «Cədvəl» (53 tarix, bazar ertəsi/çərşənbə), «Nəticələr», «Tanınmadı».
Quraşdırma: `deploy/sheets/README.md`. Tələ: Apps Script POST-u 302 ilə yönləndirir, httpx `follow_redirects=True` olmalıdır.

## Yalnız bir qrup saxlamaq (2026-12-07)

İstifadəçi: «saytda yalnız Afina qrupu qalsın». Qrup silmə API-si YOXDUR, ona görə
`deploy/keep_only_chats.py` (əl ilə, VPS-də): `--keep Afina` əvvəl göstərir, `--apply`
hər bazanın surətini `/var/backups/masterai/before-keep-only-*`-a alıb qalan QRUP çatlarını və
onlara bağlı dərs/tapşırıq/sessiya/mesaj/ödənişi silir. Birbaşa çatlar, hesablar, xərclər qalır;
konspekt dərcdən çıxır, silinmir. Banklar yalnız `--delete-banks` (saxlanan qrupda işlənməyənlər)
və ya `--delete-bank-ids` ilə silinir. Ad bir qrupa uyğun gəlməsə heç nə etmir.

## Keçmiş sessiyaların nəticəsi saytda (2026-12-08)

Real hadisə: müəllim quiz keçirdi (17 tələbə), səhifəni bağlayandan sonra nəticəni saytda tapa bilmədi. Hesabat bazada
(`report_json`) idi, amma yalnız bitdiyi anda host konsolunda görünürdü; bitmiş sessiyanın host WebSocket-i rədd olunur.
İndi `sessiyalar.html`-də «Keçmiş sessiyalar» (`GET /live/sessions` → «Nəticələr» → `GET .../report`: sıralama, sual-sual
təhlil, çətinlik), `?sessionId=` bitmiş sessiyaya düşəndə də nəticəni göstərir.

**Server yenidən başlayanda sessiya `active` qala bilir (2026-12-08).** Sessiyanı vaxt bitəndə bağlayan `watch_session_duration`
fon tapşırığı proses yaddaşındadır: sessiya gedərkən deploy olsa, sessiya SONSUZA QƏDƏR `active` qalır, hesabat yazılmır
(nəticə saytda, Sheet-də və botda yoxdur). İndi `GET /live/sessions/{id}/report` vaxtı bitmiş `active` sessiyanı özü bağlayır
(`live_session_runner.finalize_if_expired`: hesabat + Sheet), «Keçmiş sessiyalar» bitməmişləri də göstərir.


## Cloudflare-ə keçid (2026-12-09-dan)

İki kəsintidən sonra (droplet silindi, sonra əlçatmaz oldu) istifadəçi DigitalOcean-dan tam çıxmağı istədi.
Plan: https://claude.ai/artifact/5Rx9Ln677kpWoqTgjDDNP1. Seçim: backend YENİDƏN YAZILMIR - eyni FastAPI
Cloudflare Containers-də, SQLite Litestream ilə R2-yə, Chrome → Browser Rendering. Addımlar: `deploy/CLOUDFLARE.md`.
**Mərhələ 1:** sayt Workers Static Assets-dədir (`cloudflare/site/`), `html_handling: "none"` QƏSDƏNDİR (defolt
`.html`-i atır, `nav.js`/`page-shell.js`/`license.js` isə fayl adına baxır). API `api.masterai.prdostu.com`-dadır.
