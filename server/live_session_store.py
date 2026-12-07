"""Canlı sinif sessiyaları — SQLite saxlanması.

Sessiya BİR SİNFƏ (qrup çatına) bağlıdır: `chat_id` müəllimin hansı
sinifdə başlatdığını, `created_by` isə host konsolunun kimə açılacağını
saxlayır.

PIN TARİXÇƏSİ: PIN ilə qoşulma 2026-09-11-də silinmişdi, 2026-10-30-da
istifadəçi qərarı ilə QAYIDIB. İndi iki yol yanaşı işləyir: sinif üzvü
çatdan (hesabla) qoşulur, hesabsız tələbə isə PIN və ya linklə, öz
adını yazaraq «qonaq» kimi qoşulur. Qonaq `user_id`-siz, `guest_key`
ilə saxlanılır — açar brauzerdə yaranır və səhifə yenilənəndə eyni
sətrə qayıtmağa imkan verir (bax `add_guest_participant`).

`live_sessions`/`live_participants`/`live_answers` `question_sets`-dən
(bax `question_set_store.py`) ayrıdır — bu, "hansı sual bankı" ilə "hansı
canlı yarış" arasındakı fərqdir (bir sual bankı ilə vaxtaşırı bir neçə
sessiya keçirilə bilər).

`threading.RLock()` bütün metodları əhatə edir. Reentrant olmalıdır,
çünki `create_session()` kilid altında `self.get()` çağırır (əvvəl
səbəb PIN unikallığı yoxlaması idi — PIN getdi, reentrantlıq QALDI).
Səbəb üçün bax `user_store.py`-nin modul qeydi.
"""

from __future__ import annotations

import secrets
import sqlite3
import threading
from datetime import datetime, timezone


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class LiveSessionStore:
    def __init__(self, path: str = "live_sessions.db") -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS live_sessions (
                    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
                    question_set_id         INTEGER NOT NULL,
                    pin                     TEXT NOT NULL,
                    status                  TEXT NOT NULL,
                    current_question_index  INTEGER NOT NULL,
                    report_json             TEXT,
                    created_at              TEXT NOT NULL
                );

                -- `duration_seconds`/`started_at`: fərdi templi canlı sessiya
                -- (bax `.planning/2026-09-08-masterai-live-session-pacing/`)
                -- — sual-üzrə paylaşılan `current_question_index` artıq
                -- irəliləmə üçün istifadə OLUNMUR (hər iştirakçının öz
                -- indeksi cavab sayından törəyir), yalnız BİR ÜMUMİ
                -- sessiya-səviyyəli vaxt limiti üçün bu iki sütun əlavə edilib.

                CREATE TABLE IF NOT EXISTS live_participants (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id   INTEGER NOT NULL,
                    display_name TEXT NOT NULL,
                    joined_at    TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS live_answers (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id     INTEGER NOT NULL,
                    participant_id INTEGER NOT NULL,
                    question_index INTEGER NOT NULL,
                    chosen_index   INTEGER NOT NULL,
                    is_correct     INTEGER NOT NULL,
                    answered_at    TEXT NOT NULL
                );
                """
            )
            try:
                self._conn.execute(
                    "ALTER TABLE live_participants ADD COLUMN user_id INTEGER"
                )
            except sqlite3.OperationalError:
                pass  # sütun artıq var (mövcud DB) — bax `user_store.py`-nin eyni naxışı
            try:
                self._conn.execute(
                    "ALTER TABLE live_sessions ADD COLUMN duration_seconds INTEGER"
                )
            except sqlite3.OperationalError:
                pass
            try:
                self._conn.execute(
                    "ALTER TABLE live_sessions ADD COLUMN started_at TEXT"
                )
            except sqlite3.OperationalError:
                pass
            # `chat_id`/`created_by` — sessiya artıq bir SİNFƏ (qrup çatına)
            # bağlıdır. Sütunlar NULLABLE-dır: canlı bazadakı köhnə (PIN)
            # sessiyalar çatsızdır və tarixçədə oxunmalıdır. Məcburilik
            # ENDPOINT qatındadır (bax `POST /live/sessions`).
            try:
                self._conn.execute("ALTER TABLE live_sessions ADD COLUMN chat_id INTEGER")
            except sqlite3.OperationalError:
                pass
            try:
                self._conn.execute("ALTER TABLE live_sessions ADD COLUMN created_by INTEGER")
            except sqlite3.OperationalError:
                pass
            # Qonaq (PIN ilə hesabsız) iştirakçının brauzer açarı. Hesablı
            # iştirakçıda NULL-dur, qonaqda isə `user_id` NULL-dur.
            try:
                self._conn.execute("ALTER TABLE live_participants ADD COLUMN guest_key TEXT")
            except sqlite3.OperationalError:
                pass
            self._conn.commit()

    # ---- sessiyalar ------------------------------------------------

    def _generate_unique_pin(self) -> str:
        """6 rəqəmli PIN, BİTMƏMİŞ sessiyalar arasında unikal.

        Bitmiş sessiyaların PIN-i təkrar işlənə bilər: `get_by_pin`
        onları onsuz da qaytarmır. `secrets` — PIN təxmin edilməməlidir.
        """
        while True:
            pin = f"{secrets.randbelow(1_000_000):06d}"
            if self.get_by_pin(pin) is None:
                return pin

    def create_session(
        self,
        question_set_id: int,
        chat_id: int | None = None,
        created_by: int | None = None,
    ) -> dict:
        """Yeni sessiya.

        `chat_id`/`created_by` store qatında KÖNÜLLÜDÜR — canlı
        bazadakı köhnə sessiyalarda onlar NULL-dur və həmin sətirlər
        oxunmalıdır. `POST /live/sessions` isə hər ikisini doldurur.

        `created_by` host konsolunun kimə açılacağını həll edir: çatda
        bir neçə müəllim ola bilər, amma konsol YALNIZ sessiyanı
        başladanındır.
        """
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO live_sessions "
                "(question_set_id, pin, status, current_question_index, report_json, "
                "created_at, chat_id, created_by) "
                "VALUES (?, ?, 'waiting', 0, NULL, ?, ?, ?)",
                (question_set_id, self._generate_unique_pin(), _utc_now_iso(), chat_id, created_by),
            )
            self._conn.commit()
            return self.get(cur.lastrowid)

    def active_for_chat(self, chat_id: int | None) -> dict | None:
        """Çatın BİTMƏMİŞ sessiyası — `chat.html` bunu kart kimi göstərir.

        `waiting` VƏ `active` hallarının hər ikisi qaytarılır: gec
        qoşulma açıqdır, yəni sessiya başlayandan sonra da çatda
        görünməlidir, yoxsa gecikən tələbə onu tapa bilməz.

        `chat_id is None` üçün DƏRHAL `None`: köhnə sessiyalarda bu
        sütun NULL-dur və SQL-də `= NULL` heç vaxt doğru olmasa da,
        bu qorunmanı açıq saxlamaq ucuzdur.
        """
        if chat_id is None:
            return None
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, question_set_id, pin, status, current_question_index, "
                "report_json, created_at, duration_seconds, started_at, chat_id, created_by "
                "FROM live_sessions WHERE chat_id = ? AND status != 'finished' "
                "ORDER BY id DESC LIMIT 1",
                (chat_id,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def list_recent_in_chats(self, chat_ids: list[int], limit: int = 20) -> list[dict]:
        """Verilmiş çatların ən son sessiyaları (Telegram botu saytdan açılanı da görsün)."""
        if not chat_ids:
            return []
        with self._lock:
            placeholders = ",".join("?" for _ in chat_ids)
            cur = self._conn.execute(
                "SELECT id, question_set_id, status, created_at, chat_id "
                f"FROM live_sessions WHERE chat_id IN ({placeholders}) "
                "ORDER BY id DESC LIMIT ?",
                (*chat_ids, limit),
            )
            return [dict(row) for row in cur.fetchall()]

    def latest_for_question_sets(self, question_set_ids: list[int]) -> dict | None:
        """Verilmiş sual banklarına aid ƏN SON sessiya.

        `live_sessions` və `question_sets` AYRI bazalardadır (bax
        `question_set_store.py` modul qeydi), ona görə SQL JOIN mümkün
        deyil — bank id-ləri çağırandan gəlir.
        """
        if not question_set_ids:
            return None
        with self._lock:
            placeholders = ",".join("?" for _ in question_set_ids)
            cur = self._conn.execute(
                "SELECT id, question_set_id, pin, status, current_question_index, "
                "created_at, started_at, duration_seconds "
                f"FROM live_sessions WHERE question_set_id IN ({placeholders}) "
                "ORDER BY id DESC LIMIT 1",
                tuple(question_set_ids),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def get(self, session_id: int) -> dict | None:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, question_set_id, pin, status, current_question_index, "
                "report_json, created_at, duration_seconds, started_at, chat_id, created_by "
                "FROM live_sessions WHERE id = ?",
                (session_id,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def get_by_pin(self, pin: str) -> dict | None:
        """BİTMƏMİŞ sessiya PIN ilə. Boş PIN (09-11 - 10-30 arası
        yaradılmış sessiyalar boş sətir yazırdı) heç vaxt tapılmır."""
        if not pin:
            return None
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, question_set_id, pin, status, current_question_index, "
                "report_json, created_at, duration_seconds, started_at, chat_id, created_by "
                "FROM live_sessions WHERE pin = ? AND status != 'finished' "
                "ORDER BY id DESC LIMIT 1",
                (pin,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def start(self, session_id: int, duration_seconds: int) -> dict:
        """Sessiyanı 'active' edir, ümumi vaxt büdcəsini (saniyə) və
        başlama anını qeyd edir — bax `.planning/2026-09-08-masterai-live-
        session-pacing/`, fərdi templi model bunun üzərində qurulur."""
        with self._lock:
            self._conn.execute(
                "UPDATE live_sessions SET status = 'active', duration_seconds = ?, "
                "started_at = ? WHERE id = ?",
                (duration_seconds, _utc_now_iso(), session_id),
            )
            self._conn.commit()
            return self.get(session_id)

    def set_status(self, session_id: int, status: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE live_sessions SET status = ? WHERE id = ?", (status, session_id)
            )
            self._conn.commit()

    def advance(self, session_id: int) -> dict:
        """`current_question_index`-i 1 artırır. Sessiyanın bitib-bitmədiyi
        (indeks sual sayını keçib-keçmədiyi) qərarı çağıranın (runner-in)
        işidir — bu store sual sayını bilmir (bax `question_set_store`)."""
        with self._lock:
            session = self.get(session_id)
            if session is None:
                raise ValueError(f"session_id={session_id} üçün sessiya yoxdur")
            self._conn.execute(
                "UPDATE live_sessions SET current_question_index = ? WHERE id = ?",
                (session["current_question_index"] + 1, session_id),
            )
            self._conn.commit()
            return self.get(session_id)

    def save_report(self, session_id: int, report_json: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE live_sessions SET report_json = ? WHERE id = ?", (report_json, session_id)
            )
            self._conn.commit()

    # ---- iştirakçılar ------------------------------------------------

    def add_participant(self, session_id: int, display_name: str, user_id: int) -> dict:
        """TAP-VƏ-YA-YARAT: (sessiya, istifadəçi) cütü üçün BİR sətir.

        `user_id` MƏCBURİDİR (2026-09-11, Faza 4). Əvvəl könüllü idi,
        çünki PIN qoşulması hesabsız da mümkün idi — belə iştirakçılar
        `user_id IS NULL` ilə yazılırdı və nəticələri HEÇ KİMİN
        tarixçəsinə düşmürdü. Anonim yol silindi; indi hər nəticə bir
        hesaba bağlıdır. Sütun sxemdə nullable qalır: canlı bazada
        köhnə anonim sətirlər var və onlar silinmir.

        NİYƏ SADƏ `INSERT` DEYİL (2026-09-12, real produksiya bug-ı,
        sessiya #31): hər WebSocket bağlantısı `add_participant`
        çağırır, tələbə isə səhifəni yeniləyir, telefonu kilidlənir,
        şəbəkəsi kəsilir. Sadə `INSERT` ilə canlı bazada bir Amil ÜÇ
        sətirlə göründü (07:02:48, 07:03:02, 07:04:15) — balı üç yerə
        bölündü, hesabatdakı sıralama yanlış oldu, özü də qayıdanda
        yenidən 0-cı sualdan başladı (cavab sayı yeni sətirdə sıfır
        idi). `joined_at` İLK qoşulmanı saxlayır; `display_name` isə
        hesabdakı cari ada yenilənir.

        Köhnə anonim (`user_id IS NULL`) sətirlər bu axtarışa düşmür —
        `user_id` indi həmişə dolu olduğu üçün sadə bərabərlik kifayətdir.
        """
        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM live_participants WHERE session_id = ? AND user_id = ? "
                "ORDER BY id LIMIT 1",
                (session_id, user_id),
            ).fetchone()
            if existing is not None:
                self._conn.execute(
                    "UPDATE live_participants SET display_name = ? WHERE id = ?",
                    (display_name, existing["id"]),
                )
                self._conn.commit()
                return self.get_participant(existing["id"])

            cur = self._conn.execute(
                "INSERT INTO live_participants (session_id, display_name, joined_at, user_id) "
                "VALUES (?, ?, ?, ?)",
                (session_id, display_name, _utc_now_iso(), user_id),
            )
            self._conn.commit()
            return self.get_participant(cur.lastrowid)

    def find_guest(self, session_id: int, guest_key: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id FROM live_participants WHERE session_id = ? AND guest_key = ? "
                "ORDER BY id LIMIT 1",
                (session_id, guest_key),
            ).fetchone()
            return self.get_participant(row["id"]) if row else None

    def add_guest_participant(self, session_id: int, display_name: str, guest_key: str) -> dict:
        """Qonaq üçün TAP-VƏ-YA-YARAT — `add_participant`-in eyni
        səbəbi (sessiya #31 təkrar sətir bug-ı): səhifəni yeniləyən
        qonaq brauzerdəki eyni `guest_key` ilə qayıdır və köhnə
        sətrinə (cavabları ilə birlikdə) düşür."""
        with self._lock:
            existing = self.find_guest(session_id, guest_key)
            if existing is not None:
                self._conn.execute(
                    "UPDATE live_participants SET display_name = ? WHERE id = ?",
                    (display_name, existing["id"]),
                )
                self._conn.commit()
                return self.get_participant(existing["id"])
            cur = self._conn.execute(
                "INSERT INTO live_participants (session_id, display_name, joined_at, user_id, guest_key) "
                "VALUES (?, ?, ?, NULL, ?)",
                (session_id, display_name, _utc_now_iso(), guest_key),
            )
            self._conn.commit()
            return self.get_participant(cur.lastrowid)

    def count_guests(self, session_id: int) -> int:
        with self._lock:
            return self._conn.execute(
                "SELECT COUNT(*) FROM live_participants WHERE session_id = ? AND guest_key IS NOT NULL",
                (session_id,),
            ).fetchone()[0]

    def get_participant(self, participant_id: int) -> dict | None:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, session_id, display_name, joined_at, user_id "
                "FROM live_participants WHERE id = ?",
                (participant_id,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def list_participants(self, session_id: int) -> list[dict]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, session_id, display_name, joined_at, user_id FROM live_participants "
                "WHERE session_id = ? ORDER BY joined_at",
                (session_id,),
            )
            return [dict(row) for row in cur.fetchall()]

    def count_participants(self, session_id: int) -> int:
        with self._lock:
            cur = self._conn.execute(
                "SELECT COUNT(*) FROM live_participants WHERE session_id = ?", (session_id,)
            )
            return cur.fetchone()[0]

    # ---- cavablar ------------------------------------------------

    def has_answered(self, session_id: int, participant_id: int, question_index: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "SELECT 1 FROM live_answers WHERE session_id = ? AND participant_id = ? "
                "AND question_index = ?",
                (session_id, participant_id, question_index),
            )
            return cur.fetchone() is not None

    def record_answer(
        self, session_id: int, participant_id: int, question_index: int,
        chosen_index: int, is_correct: bool,
    ) -> dict:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO live_answers "
                "(session_id, participant_id, question_index, chosen_index, is_correct, answered_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (session_id, participant_id, question_index, chosen_index, int(is_correct), _utc_now_iso()),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT id, session_id, participant_id, question_index, chosen_index, "
                "is_correct, answered_at FROM live_answers WHERE id = ?",
                (cur.lastrowid,),
            ).fetchone()
            data = dict(row)
            data["is_correct"] = bool(data["is_correct"])
            return data

    def count_answers_by_participant(self, session_id: int, participant_id: int) -> int:
        """Bu iştirakçının artıq verdiyi cavabların sayı — fərdi templi
        modeldə bu, onun CARİ sual indeksinə bərabərdir (cavabsız irəliləmə
        mümkün olmadığı üçün ayrıca "current_index" sütunu lazım deyil)."""
        with self._lock:
            cur = self._conn.execute(
                "SELECT COUNT(*) FROM live_answers WHERE session_id = ? AND participant_id = ?",
                (session_id, participant_id),
            )
            return cur.fetchone()[0]

    def list_answers_for_participant(self, session_id: int, participant_id: int) -> list[dict]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, session_id, participant_id, question_index, chosen_index, "
                "is_correct, answered_at FROM live_answers "
                "WHERE session_id = ? AND participant_id = ? ORDER BY question_index",
                (session_id, participant_id),
            )
            rows = [dict(row) for row in cur.fetchall()]
            for row in rows:
                row["is_correct"] = bool(row["is_correct"])
            return rows

    def list_answers_for_question(self, session_id: int, question_index: int) -> list[dict]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, session_id, participant_id, question_index, chosen_index, "
                "is_correct, answered_at FROM live_answers "
                "WHERE session_id = ? AND question_index = ?",
                (session_id, question_index),
            )
            rows = [dict(row) for row in cur.fetchall()]
            for row in rows:
                row["is_correct"] = bool(row["is_correct"])
            return rows

    def list_answers_for_session(self, session_id: int) -> list[dict]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, session_id, participant_id, question_index, chosen_index, "
                "is_correct, answered_at FROM live_answers WHERE session_id = ? "
                "ORDER BY question_index, answered_at",
                (session_id,),
            )
            rows = [dict(row) for row in cur.fetchall()]
            for row in rows:
                row["is_correct"] = bool(row["is_correct"])
            return rows

    def answer_stats_for_question_set(self, question_set_id: int) -> dict[int, tuple[int, int]]:
        """`{question_index: (düzgün, cəmi)}` — bankın BÜTÜN canlı
        sessiyaları üzrə (qonaq cavabları daxil). Kumulyativ quiz sinfin
        səhv etdiyi sualları bununla tapır."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT a.question_index AS idx, SUM(a.is_correct) AS correct, COUNT(*) AS total "
                "FROM live_answers a JOIN live_sessions s ON s.id = a.session_id "
                "WHERE s.question_set_id = ? GROUP BY a.question_index",
                (question_set_id,),
            ).fetchall()
            return {row[0]: (row[1], row[2]) for row in rows}

    def list_participations_for_user(self, user_id: int) -> list[dict]:
        """Bu istifadəçinin iştirak etdiyi bütün BİTMİŞ (`finished`) canlı
        sessiyalar — Fərdi tələbə tarixçəsi üçün (bax `app.py`,
        `/history/*`). Xal ayrıca hesablanmır, `report_json`-dan (artıq
        sessiya bitəndə bir dəfə hesablanıb keşlənib) çıxarılır."""
        with self._lock:
            cur = self._conn.execute(
                "SELECT s.id as session_id, s.question_set_id, s.report_json, s.created_at, "
                "p.id as participant_id FROM live_participants p "
                "JOIN live_sessions s ON s.id = p.session_id "
                "WHERE p.user_id = ? AND s.status = 'finished' "
                "ORDER BY s.created_at DESC",
                (user_id,),
            )
            return [dict(row) for row in cur.fetchall()]

    def chat_scores_by_user(self, chat_id: int | None) -> dict[int, int]:
        """Çatın BÜTÜN sessiyaları üzrə `{user_id: düzgün cavab cəmi}`.

        NİYƏ `compute_scores`-dan AYRI: o, `participant_id` ilə
        açarlanır və BİR sessiyaya aiddir. Eyni tələbə hər sessiyada
        yeni `participant_id` alır, ona görə lövhədə bir adam bir neçə
        sətirlə görünərdi.

        `HomeworkStore.get_chat_leaderboard` ilə EYNİ müqavilə: sıfır
        xallı sətir QAYTARILMIR — çağıran üzv siyahısı ilə birləşdirib
        0-la doldurur. İki mənbə fərqli davransa, lövhədə biri üzvü
        göstərər, digəri göstərməzdi.

        `user_id IS NULL` (köhnə anonim PIN sətirləri) sayılmır: kimin
        olduğu bilinmir və `None` açarı lövhəni sındırardı.
        """
        if chat_id is None:
            return {}
        with self._lock:
            cur = self._conn.execute(
                "SELECT p.user_id AS user_id, COUNT(*) AS c "
                "FROM live_answers a "
                "JOIN live_participants p ON p.id = a.participant_id "
                "JOIN live_sessions s ON s.id = a.session_id "
                "WHERE s.chat_id = ? AND a.is_correct = 1 AND p.user_id IS NOT NULL "
                "GROUP BY p.user_id",
                (chat_id,),
            )
            return {row["user_id"]: row["c"] for row in cur.fetchall()}

    def compute_scores(self, session_id: int) -> dict[int, int]:
        """Hər iştirakçı üçün düzgün cavab sayı — heç düzgün cavabı
        olmayan iştirakçılar da 0 xalla daxildir (liderlik lövhəsi tam
        siyahı olsun deyə)."""
        with self._lock:
            participants = self.list_participants(session_id)
            scores = {p["id"]: 0 for p in participants}
            cur = self._conn.execute(
                "SELECT participant_id, COUNT(*) as c FROM live_answers "
                "WHERE session_id = ? AND is_correct = 1 GROUP BY participant_id",
                (session_id,),
            )
            for row in cur.fetchall():
                if row["participant_id"] in scores:
                    scores[row["participant_id"]] = row["c"]
            return scores

    # ---- Sahib paneli: aktivlik (spec 2026-09-29 §3) ----

    def count_sessions_in_chats_since(self, chat_ids: list[int], since_iso: str) -> int:
        if not chat_ids:
            return 0
        marks = ",".join("?" for _ in chat_ids)
        with self._lock:
            return self._conn.execute(
                f"SELECT COUNT(*) FROM live_sessions WHERE chat_id IN ({marks}) AND created_at >= ?",
                (*chat_ids, since_iso),
            ).fetchone()[0]

    def count_answers_in_chats_since(self, chat_ids: list[int], since_iso: str) -> int:
        if not chat_ids:
            return 0
        marks = ",".join("?" for _ in chat_ids)
        with self._lock:
            return self._conn.execute(
                "SELECT COUNT(*) FROM live_answers a JOIN live_sessions s ON s.id = a.session_id "
                f"WHERE s.chat_id IN ({marks}) AND a.answered_at >= ?",
                (*chat_ids, since_iso),
            ).fetchone()[0]

    def last_answer_in_chats(self, chat_ids: list[int]) -> str | None:
        if not chat_ids:
            return None
        marks = ",".join("?" for _ in chat_ids)
        with self._lock:
            return self._conn.execute(
                "SELECT MAX(a.answered_at) FROM live_answers a JOIN live_sessions s ON s.id = a.session_id "
                f"WHERE s.chat_id IN ({marks})",
                tuple(chat_ids),
            ).fetchone()[0]
