"""Canlı sinif sessiyası üçün fənn-etiketli sual bankları — SQLite saxlanması.

Mövcud `materials`/`questions` cədvəllərinə TOXUNULMUR (bax
`docs/superpowers/specs/2026-09-07-masterai-live-classroom-design.md`) —
`question_sets` çatdan asılı deyil, öz `live_questions` cədvəlinə
malikdir. Eyni ədədin `materials`/`questions`-dakı fərqli bir sətrə
təsadüfən istinad etməsinin qarşısını almaq üçün bu, QƏSDƏN tamam ayrı
cədvəllərdir (autoincrement ID-lər cədvəllər arasında paylaşılmır).

`threading.RLock()` bütün metodları əhatə edir (reentrant, çünki
`create()` öz daxilində `get()`-i çağırır) — səbəb üçün bax
`user_store.py`-nin modul qeydi (real WebSocket testində tapılan sqlite
çoxlu-thread korlanması).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

from pipeline.models import MCQQuestion
from server.course_store import DEFAULT_COURSE_ID

# Leitner 3-qutu: qutuya keçəndə növbəti baxışa qədər neçə gün.
_BOX_INTERVAL_DAYS = {1: 1, 2: 3, 3: 7}

SUBJECTS = (
    "mentiq",
    "informatika",
    "dunyagorusu",
    "azerbaycan_dili",
    "qanunvericilik",
    "xarici_dil",
    "ai_muhendisliyi",
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _question_row_to_dict(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["options"] = json.loads(data["options"])
    return data


class QuestionSetStore:
    def __init__(self, path: str = "question_sets.db") -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS question_sets (
                    id                INTEGER PRIMARY KEY AUTOINCREMENT,
                    subject           TEXT NOT NULL,
                    title             TEXT NOT NULL,
                    status            TEXT NOT NULL,
                    material_kind     TEXT NOT NULL,
                    material_location TEXT NOT NULL,
                    error             TEXT,
                    created_by        INTEGER NOT NULL,
                    created_at        TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS live_questions (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    question_set_id INTEGER NOT NULL,
                    question        TEXT NOT NULL,
                    options         TEXT NOT NULL,
                    correct_index   INTEGER NOT NULL,
                    explanation     TEXT NOT NULL,
                    created_at      TEXT NOT NULL
                );
                """
            )
            # Kurs sərhədi (spec 2026-09-29 §4): köhnə banklar kurs #1-dədir.
            try:
                self._conn.execute("ALTER TABLE question_sets ADD COLUMN course_id INTEGER")
            except sqlite3.OperationalError:
                pass
            self._conn.execute(
                "UPDATE question_sets SET course_id = ? WHERE course_id IS NULL",
                (DEFAULT_COURSE_ID,),
            )
            # Kurs profili (spec 2026-09-29 §5). Profil bankda SAXLANILIR:
            # kursun profili sonra dəyişsə, köhnə bankın hansı promptla
            # yaradıldığı bilinməlidir. Köhnə banklar imtahan profilindədir.
            for ddl in (
                "ALTER TABLE question_sets ADD COLUMN profile TEXT NOT NULL DEFAULT 'exam_prep'",
                "ALTER TABLE question_sets ADD COLUMN bank_kind TEXT NOT NULL DEFAULT 'practice'",
                "ALTER TABLE question_sets ADD COLUMN passage TEXT",
                # Çətinlik bölgüsü (Faza 2, 2026-10-30): müəllimin istədiyi
                # faizlər «30/50/20» kimi; köhnə banklarda NULL. Sualın öz
                # səviyyəsi `live_questions.difficulty`-dədir.
                "ALTER TABLE question_sets ADD COLUMN difficulty_mix TEXT",
                "ALTER TABLE live_questions ADD COLUMN difficulty TEXT",
                # Mövzu etiketi (Faza 2 PR 2, 2026-11-03) - zəif mövzu
                # analizi üçün (bax `server/topic_stats.py`). AI qoyur,
                # köhnə suallarda NULL.
                "ALTER TABLE live_questions ADD COLUMN topic TEXT",
                # Kənar mənbədən (Notion) idxal olunan sualın sabit açarı
                # (2026-12-06). Kumulyativ quiz sualı KOPYALAYIR, açar isə
                # eyni qalır: sualın bütün banklardakı nəticəsi bir yerə
                # yığılır və eyni sual bir quizdə iki dəfə düşmür. AI
                # suallarında NULL.
                "ALTER TABLE live_questions ADD COLUMN external_id TEXT",
            ):
                try:
                    self._conn.execute(ddl)
                except sqlite3.OperationalError:
                    pass
            # AI yoxlama komandası (gün 10): bankın son yoxlaması və hər
            # sualın rəyi. Sual redaktə və ya silinəndə rəyi də silinir -
            # köhnə sual üçün yazılmış rəy yeni mətnin yanında yanıldardı.
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS question_set_reviews (
                    question_set_id INTEGER PRIMARY KEY,
                    status          TEXT NOT NULL,
                    error           TEXT,
                    started_at      TEXT NOT NULL,
                    finished_at     TEXT
                );
                CREATE TABLE IF NOT EXISTS question_reviews (
                    question_id     INTEGER PRIMARY KEY,
                    question_set_id INTEGER NOT NULL,
                    verdict         TEXT NOT NULL,
                    issues          TEXT NOT NULL,
                    suggestion      TEXT
                );
                """
            )
            # Açıq suallar (Faza 1, 2026-11-03): MCQ-dan AYRI cədvəldir -
            # canlı sessiya və ev tapşırığı `live_questions`-ı 5 variantlı
            # sual kimi oxuyur, açıq sualı ora qatmaq onları sındırardı.
            # Yeni generasiya köhnə suallara ƏLAVƏ olunur, onları silmir.
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS open_question_jobs (
                    question_set_id INTEGER PRIMARY KEY,
                    status          TEXT NOT NULL,
                    error           TEXT,
                    started_at      TEXT NOT NULL,
                    finished_at     TEXT
                );
                CREATE TABLE IF NOT EXISTS open_questions (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    question_set_id INTEGER NOT NULL,
                    kind            TEXT NOT NULL,
                    question        TEXT NOT NULL,
                    model_answer    TEXT NOT NULL,
                    rubric          TEXT NOT NULL,
                    difficulty      TEXT,
                    created_at      TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_open_questions_set ON open_questions(question_set_id);
                """
            )
            # Flashcard-lar (Faza 1, PR 3, 2026-11-03): açıq suallarla eyni
            # naxış - ayrı cədvəl, generasiya ƏLAVƏ edir, silmir. Bankın
            # kartları bir çata DƏRC olunur (xülasə ilə eyni naxış, bax
            # `summary_store.py`) - tələbə oranı görməzdən əvvəl müəllim
            # baxır. `flashcard_reviews` hər (kart, tələbə) cütü üçün
            # Leitner 3-qutu vəziyyətini saxlayır.
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS flashcard_jobs (
                    question_set_id INTEGER PRIMARY KEY,
                    status          TEXT NOT NULL,
                    error           TEXT,
                    started_at      TEXT NOT NULL,
                    finished_at     TEXT
                );
                CREATE TABLE IF NOT EXISTS flashcards (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    question_set_id INTEGER NOT NULL,
                    front           TEXT NOT NULL,
                    back            TEXT NOT NULL,
                    difficulty      TEXT,
                    created_at      TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_flashcards_set ON flashcards(question_set_id);
                CREATE TABLE IF NOT EXISTS flashcard_publications (
                    question_set_id INTEGER PRIMARY KEY,
                    chat_id         INTEGER NOT NULL,
                    published_by    INTEGER NOT NULL,
                    published_at    TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS flashcard_reviews (
                    flashcard_id     INTEGER NOT NULL,
                    user_id          INTEGER NOT NULL,
                    box              INTEGER NOT NULL DEFAULT 1,
                    due_at           TEXT NOT NULL,
                    last_reviewed_at TEXT,
                    PRIMARY KEY (flashcard_id, user_id)
                );
                """
            )
            self._conn.commit()

    # ---- Açıq suallar (Faza 1, 2026-11-03) ---------------------------------

    def start_open_job(self, question_set_id: int) -> bool:
        """Generasiyanı başladır; artıq gedirsə `False`."""
        with self._lock:
            row = self._conn.execute(
                "SELECT status FROM open_question_jobs WHERE question_set_id = ?", (question_set_id,)
            ).fetchone()
            if row and row[0] == "processing":
                return False
            self._conn.execute(
                "INSERT OR REPLACE INTO open_question_jobs (question_set_id, status, error, started_at, finished_at) "
                "VALUES (?, 'processing', NULL, ?, NULL)",
                (question_set_id, _utc_now_iso()),
            )
            self._conn.commit()
            return True

    def finish_open_job(self, question_set_id: int, questions: list[dict]) -> None:
        """`questions`: [{kind, question, model_answer, rubric: [{criterion, points}], difficulty}]."""
        with self._lock:
            now = _utc_now_iso()
            for q in questions:
                self._conn.execute(
                    "INSERT INTO open_questions (question_set_id, kind, question, model_answer, rubric, "
                    "difficulty, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (question_set_id, q["kind"], q["question"], q["model_answer"],
                     json.dumps(q["rubric"], ensure_ascii=False), q.get("difficulty"), now),
                )
            self._conn.execute(
                "UPDATE open_question_jobs SET status = 'ready', finished_at = ? WHERE question_set_id = ?",
                (now, question_set_id),
            )
            self._conn.commit()

    def fail_open_job(self, question_set_id: int, error: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE open_question_jobs SET status = 'failed', error = ?, finished_at = ? "
                "WHERE question_set_id = ?",
                (error[:500], _utc_now_iso(), question_set_id),
            )
            self._conn.commit()

    def fail_interrupted_open_jobs(self, error: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE open_question_jobs SET status = 'failed', error = ?, finished_at = ? "
                "WHERE status = 'processing'",
                (error, _utc_now_iso()),
            )
            self._conn.commit()
            return cur.rowcount

    def get_open_job(self, question_set_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT status, error, started_at, finished_at FROM open_question_jobs WHERE question_set_id = ?",
                (question_set_id,),
            ).fetchone()
            return dict(row) if row else None

    @staticmethod
    def _open_row(row: sqlite3.Row) -> dict:
        data = dict(row)
        data["rubric"] = json.loads(data["rubric"])
        return data

    def list_open_questions(self, question_set_id: int) -> list[dict]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM open_questions WHERE question_set_id = ? ORDER BY id", (question_set_id,)
            )
            return [self._open_row(row) for row in cur.fetchall()]

    def get_open_question(self, open_question_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM open_questions WHERE id = ?", (open_question_id,)).fetchone()
            return self._open_row(row) if row else None

    def update_open_question(self, open_question_id: int, *, kind: str, question: str, model_answer: str,
                             rubric: list[dict], difficulty: str | None) -> dict | None:
        with self._lock:
            self._conn.execute(
                "UPDATE open_questions SET kind = ?, question = ?, model_answer = ?, rubric = ?, difficulty = ? "
                "WHERE id = ?",
                (kind, question, model_answer, json.dumps(rubric, ensure_ascii=False), difficulty,
                 open_question_id),
            )
            self._conn.commit()
            return self.get_open_question(open_question_id)

    def delete_open_question(self, open_question_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM open_questions WHERE id = ?", (open_question_id,))
            self._conn.commit()

    # ---- Flashcard-lar (Faza 1, PR 3, 2026-11-03) --------------------------

    def start_flashcard_job(self, question_set_id: int) -> bool:
        """Generasiyanı başladır; artıq gedirsə `False`."""
        with self._lock:
            row = self._conn.execute(
                "SELECT status FROM flashcard_jobs WHERE question_set_id = ?", (question_set_id,)
            ).fetchone()
            if row and row[0] == "processing":
                return False
            self._conn.execute(
                "INSERT OR REPLACE INTO flashcard_jobs (question_set_id, status, error, started_at, finished_at) "
                "VALUES (?, 'processing', NULL, ?, NULL)",
                (question_set_id, _utc_now_iso()),
            )
            self._conn.commit()
            return True

    def finish_flashcard_job(self, question_set_id: int, cards: list[dict]) -> None:
        """`cards`: [{front, back, difficulty}]."""
        with self._lock:
            now = _utc_now_iso()
            for card in cards:
                self._conn.execute(
                    "INSERT INTO flashcards (question_set_id, front, back, difficulty, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (question_set_id, card["front"], card["back"], card.get("difficulty"), now),
                )
            self._conn.execute(
                "UPDATE flashcard_jobs SET status = 'ready', finished_at = ? WHERE question_set_id = ?",
                (now, question_set_id),
            )
            self._conn.commit()

    def fail_flashcard_job(self, question_set_id: int, error: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE flashcard_jobs SET status = 'failed', error = ?, finished_at = ? WHERE question_set_id = ?",
                (error[:500], _utc_now_iso(), question_set_id),
            )
            self._conn.commit()

    def fail_interrupted_flashcard_jobs(self, error: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE flashcard_jobs SET status = 'failed', error = ?, finished_at = ? WHERE status = 'processing'",
                (error, _utc_now_iso()),
            )
            self._conn.commit()
            return cur.rowcount

    def get_flashcard_job(self, question_set_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT status, error, started_at, finished_at FROM flashcard_jobs WHERE question_set_id = ?",
                (question_set_id,),
            ).fetchone()
            return dict(row) if row else None

    def list_flashcards(self, question_set_id: int) -> list[dict]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM flashcards WHERE question_set_id = ? ORDER BY id", (question_set_id,)
            )
            return [dict(row) for row in cur.fetchall()]

    def get_flashcard(self, flashcard_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM flashcards WHERE id = ?", (flashcard_id,)).fetchone()
            return dict(row) if row else None

    def update_flashcard(self, flashcard_id: int, *, front: str, back: str, difficulty: str | None) -> dict | None:
        with self._lock:
            self._conn.execute(
                "UPDATE flashcards SET front = ?, back = ?, difficulty = ? WHERE id = ?",
                (front, back, difficulty, flashcard_id),
            )
            self._conn.commit()
            return self.get_flashcard(flashcard_id)

    def delete_flashcard(self, flashcard_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM flashcards WHERE id = ?", (flashcard_id,))
            self._conn.execute("DELETE FROM flashcard_reviews WHERE flashcard_id = ?", (flashcard_id,))
            self._conn.commit()

    def publish_flashcards(self, question_set_id: int, chat_id: int, published_by: int) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO flashcard_publications (question_set_id, chat_id, published_by, published_at) "
                "VALUES (?, ?, ?, ?)",
                (question_set_id, chat_id, published_by, _utc_now_iso()),
            )
            self._conn.commit()

    def unpublish_flashcards(self, question_set_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM flashcard_publications WHERE question_set_id = ?", (question_set_id,))
            self._conn.commit()

    def get_flashcard_publication(self, question_set_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM flashcard_publications WHERE question_set_id = ?", (question_set_id,)
            ).fetchone()
            return dict(row) if row else None

    def list_published_flashcard_decks_for_chats(self, chat_ids: list[int]) -> list[dict]:
        """Verilmiş çatlara dərc olunmuş, hazır kartı olan banklar."""
        if not chat_ids:
            return []
        marks = ",".join("?" * len(chat_ids))
        with self._lock:
            rows = self._conn.execute(
                f"SELECT p.question_set_id, p.chat_id, p.published_at FROM flashcard_publications p "
                f"WHERE p.chat_id IN ({marks}) "
                "AND EXISTS (SELECT 1 FROM flashcards f WHERE f.question_set_id = p.question_set_id) "
                "ORDER BY p.published_at DESC",
                tuple(chat_ids),
            ).fetchall()
            return [dict(row) for row in rows]

    # ---- Flashcard aralıqlı təkrarı (Leitner 3-qutu) -----------------------

    def flashcard_review_state(self, flashcard_id: int, user_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM flashcard_reviews WHERE flashcard_id = ? AND user_id = ?",
                (flashcard_id, user_id),
            ).fetchone()
            return dict(row) if row else None

    def list_due_flashcards(self, question_set_id: int, user_id: int) -> list[dict]:
        """Kart + tələbənin bu kartdakı vəziyyəti (yoxdursa yeni sayılır,
        həmişə vaxtı çatıb)."""
        now = _utc_now_iso()
        with self._lock:
            rows = self._conn.execute(
                "SELECT f.*, r.box AS review_box, r.due_at AS review_due_at FROM flashcards f "
                "LEFT JOIN flashcard_reviews r ON r.flashcard_id = f.id AND r.user_id = ? "
                "WHERE f.question_set_id = ? AND (r.due_at IS NULL OR r.due_at <= ?) "
                "ORDER BY (r.due_at IS NULL) DESC, r.due_at ASC, f.id ASC",
                (user_id, question_set_id, now),
            ).fetchall()
            return [dict(row) for row in rows]

    def count_due_flashcards(self, question_set_id: int, user_id: int) -> tuple[int, int]:
        """(vaxtı çatmış say, cəmi say)."""
        now = _utc_now_iso()
        with self._lock:
            total = self._conn.execute(
                "SELECT COUNT(*) FROM flashcards WHERE question_set_id = ?", (question_set_id,)
            ).fetchone()[0]
            due = self._conn.execute(
                "SELECT COUNT(*) FROM flashcards f LEFT JOIN flashcard_reviews r "
                "ON r.flashcard_id = f.id AND r.user_id = ? "
                "WHERE f.question_set_id = ? AND (r.due_at IS NULL OR r.due_at <= ?)",
                (user_id, question_set_id, now),
            ).fetchone()[0]
            return due, total

    def record_flashcard_review(self, flashcard_id: int, user_id: int, know: bool) -> dict:
        """Leitner 3-qutu: bilirsə qutu bir artır (ən çox 3) və növbəti
        baxış intervalı uzanır; bilmirsə 1-ci qutuya düşür, tezliklə
        yenidən görünür (eyni sessiyada dərhal təkrarlanmasın deyə 10
        dəqiqəlik gecikmə)."""
        now = datetime.now(timezone.utc)
        with self._lock:
            current = self.flashcard_review_state(flashcard_id, user_id)
            box = current["box"] if current else 1
            if know:
                box = min(box + 1, 3)
                due = now + timedelta(days=_BOX_INTERVAL_DAYS[box])
            else:
                box = 1
                due = now + timedelta(minutes=10)
            self._conn.execute(
                "INSERT INTO flashcard_reviews (flashcard_id, user_id, box, due_at, last_reviewed_at) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(flashcard_id, user_id) DO UPDATE SET "
                "box = excluded.box, due_at = excluded.due_at, last_reviewed_at = excluded.last_reviewed_at",
                (flashcard_id, user_id, box, due.isoformat(), now.isoformat()),
            )
            self._conn.commit()
            return {"box": box, "due_at": due.isoformat()}

    # ---- AI yoxlama komandası (gün 10) ------------------------------------

    def start_review(self, question_set_id: int) -> bool:
        """Yoxlamanı başladır; artıq gedirsə `False` (ikinci paralel yoxlama yoxdur)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT status FROM question_set_reviews WHERE question_set_id = ?", (question_set_id,)
            ).fetchone()
            if row and row[0] == "processing":
                return False
            self._conn.execute(
                "INSERT OR REPLACE INTO question_set_reviews (question_set_id, status, error, started_at, finished_at) "
                "VALUES (?, 'processing', NULL, ?, NULL)",
                (question_set_id, _utc_now_iso()),
            )
            self._conn.commit()
            return True

    def finish_review(self, question_set_id: int, items: list[dict]) -> None:
        """`items`: [{question_id, verdict, issues: [...], suggestion: dict|None}]. Köhnə rəylər silinir."""
        with self._lock:
            self._conn.execute("DELETE FROM question_reviews WHERE question_set_id = ?", (question_set_id,))
            for item in items:
                self._conn.execute(
                    "INSERT OR REPLACE INTO question_reviews (question_id, question_set_id, verdict, issues, suggestion) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (item["question_id"], question_set_id, item["verdict"],
                     json.dumps(item["issues"], ensure_ascii=False),
                     json.dumps(item["suggestion"], ensure_ascii=False) if item.get("suggestion") else None),
                )
            self._conn.execute(
                "UPDATE question_set_reviews SET status = 'ready', finished_at = ? WHERE question_set_id = ?",
                (_utc_now_iso(), question_set_id),
            )
            self._conn.commit()

    def fail_review(self, question_set_id: int, error: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE question_set_reviews SET status = 'failed', error = ?, finished_at = ? "
                "WHERE question_set_id = ?",
                (error[:500], _utc_now_iso(), question_set_id),
            )
            self._conn.commit()

    def fail_interrupted_reviews(self, error: str) -> int:
        """Servis yenidən başlayanda yarımçıq qalmış yoxlamalar (fon işi ölüb)."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE question_set_reviews SET status = 'failed', error = ?, finished_at = ? "
                "WHERE status = 'processing'",
                (error, _utc_now_iso()),
            )
            self._conn.commit()
            return cur.rowcount

    def get_review(self, question_set_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT status, error, started_at, finished_at FROM question_set_reviews WHERE question_set_id = ?",
                (question_set_id,),
            ).fetchone()
            if not row:
                return None
            items = [
                {"question_id": r[0], "verdict": r[1], "issues": json.loads(r[2]),
                 "suggestion": json.loads(r[3]) if r[3] else None}
                for r in self._conn.execute(
                    "SELECT question_id, verdict, issues, suggestion FROM question_reviews "
                    "WHERE question_set_id = ? ORDER BY question_id",
                    (question_set_id,),
                )
            ]
            return {"status": row[0], "error": row[1], "started_at": row[2], "finished_at": row[3], "items": items}

    def create(
        self,
        subject: str,
        title: str,
        material_kind: str,
        material_location: str,
        created_by: int,
        course_id: int = DEFAULT_COURSE_ID,
        profile: str = "exam_prep",
        bank_kind: str = "practice",
        difficulty_mix: str | None = None,
    ) -> dict:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO question_sets "
                "(subject, title, status, material_kind, material_location, error, created_by, "
                "created_at, course_id, profile, bank_kind, difficulty_mix) "
                "VALUES (?, ?, 'processing', ?, ?, NULL, ?, ?, ?, ?, ?, ?)",
                (subject, title, material_kind, material_location, created_by, _utc_now_iso(),
                 course_id, profile, bank_kind, difficulty_mix),
            )
            self._conn.commit()
            return self.get(cur.lastrowid)

    def get(self, question_set_id: int) -> dict | None:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, subject, title, status, material_kind, material_location, "
                "error, created_by, created_at, course_id, profile, bank_kind, difficulty_mix FROM question_sets WHERE id = ?",
                (question_set_id,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def list_all(self) -> list[dict]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, subject, title, status, material_kind, material_location, "
                "error, created_by, created_at, course_id, profile, bank_kind, difficulty_mix FROM question_sets ORDER BY created_at DESC"
            )
            return [dict(row) for row in cur.fetchall()]

    def set_subject(self, question_set_id: int, subject: str) -> None:
        """Notion sinxronu bankın fənni dəyişibsə onu düzəldir."""
        with self._lock:
            self._conn.execute("UPDATE question_sets SET subject = ? WHERE id = ?", (subject, question_set_id))
            self._conn.commit()

    def set_material_location(self, question_set_id: int, location: str) -> None:
        """Notion sinxronu əl ilə idxal olunmuş banka dərsin sabit ünvanını yazır."""
        with self._lock:
            self._conn.execute(
                "UPDATE question_sets SET material_location = ? WHERE id = ?", (location, question_set_id)
            )
            self._conn.commit()

    def mark_ready(self, question_set_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE question_sets SET status = 'ready' WHERE id = ?", (question_set_id,)
            )
            self._conn.commit()

    def mark_failed(self, question_set_id: int, error: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE question_sets SET status = 'failed', error = ? WHERE id = ?",
                (error, question_set_id),
            )
            self._conn.commit()

    def fail_interrupted(self, error: str) -> int:
        """Başlanğıcda: `processing` qalmış bankların emal task-ı servislə
        birlikdə ölüb (task proses-daxilidir, `-w 1`). Qaytarır: neçə sətir."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE question_sets SET status = 'failed', error = ? WHERE status = 'processing'",
                (error,),
            )
            self._conn.commit()
            return cur.rowcount

    def add_question(self, question_set_id: int, mcq: MCQQuestion, external_id: str | None = None) -> dict:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO live_questions "
                "(question_set_id, question, options, correct_index, explanation, created_at, difficulty, topic, "
                "external_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    question_set_id,
                    mcq.question,
                    json.dumps(mcq.options, ensure_ascii=False),
                    mcq.correct_index,
                    mcq.explanation,
                    _utc_now_iso(),
                    mcq.difficulty,
                    mcq.topic,
                    external_id,
                ),
            )
            self._conn.commit()
            return self.get_question(cur.lastrowid)

    def get_question(self, question_id: int) -> dict | None:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, question_set_id, question, options, correct_index, explanation, created_at, "
                "difficulty, topic, external_id FROM live_questions WHERE id = ?",
                (question_id,),
            )
            row = cur.fetchone()
            return _question_row_to_dict(row) if row else None

    def update_question(
        self,
        question_id: int,
        question: str,
        options: list[str],
        correct_index: int,
        explanation: str,
        difficulty: str | None = None,
        topic: str | None = None,
    ) -> dict | None:
        """Müəllimin sual redaktəsi (bax Sual redaktə/təsdiq ekranı, Faza 5)
        — sual sayı/sırası dəyişmir, yalnız məzmun yenilənir.
        `difficulty=None`/`topic=None` o sahəyə TOXUNMUR (köhnə client
        onları göndərmir)."""
        with self._lock:
            self._conn.execute("DELETE FROM question_reviews WHERE question_id = ?", (question_id,))
            self._conn.execute(
                "UPDATE live_questions SET question = ?, options = ?, correct_index = ?, "
                "explanation = ?, difficulty = COALESCE(?, difficulty), topic = COALESCE(?, topic) WHERE id = ?",
                (question, json.dumps(options, ensure_ascii=False), correct_index, explanation,
                 difficulty, topic, question_id),
            )
            self._conn.commit()
            return self.get_question(question_id)

    def delete_question(self, question_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM live_questions WHERE id = ?", (question_id,))
            self._conn.execute("DELETE FROM question_reviews WHERE question_id = ?", (question_id,))
            self._conn.commit()

    def list_questions(self, question_set_id: int) -> list[dict]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, question_set_id, question, options, correct_index, explanation, created_at, "
                "difficulty, topic, external_id FROM live_questions WHERE question_set_id = ? ORDER BY id",
                (question_set_id,),
            )
            return [_question_row_to_dict(row) for row in cur.fetchall()]

    def set_passage(self, question_set_id: int, passage: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE question_sets SET passage = ? WHERE id = ?", (passage, question_set_id)
            )
            self._conn.commit()

    def get_passage(self, question_set_id: int) -> str | None:
        """Reading mətni ayrıca oxunur — siyahı sorğularına (hər bank ~3000
        simvol) qatılmır."""
        with self._lock:
            row = self._conn.execute(
                "SELECT passage FROM question_sets WHERE id = ?", (question_set_id,)
            ).fetchone()
            return row[0] if row else None

    def count_by_creator_since(self, user_id: int, since_iso: str) -> int:
        """Gündəlik yükləmə limiti üçün (bax `MaterialStore.count_by_uploader_since`)."""
        with self._lock:
            return self._conn.execute(
                # İdxal və kumulyativ banklar AI çağırmır - limitə sayılmır.
                "SELECT COUNT(*) FROM question_sets WHERE created_by = ? AND created_at >= ? "
                "AND material_kind NOT IN ('import', 'cumulative')",
                (user_id, since_iso),
            ).fetchone()[0]

    def count_by_course_since(self, course_id: int, since_iso: str) -> int:
        with self._lock:
            return self._conn.execute(
                "SELECT COUNT(*) FROM question_sets WHERE course_id = ? AND created_at >= ?",
                (course_id, since_iso),
            ).fetchone()[0]

    def last_created_in_course(self, course_id: int) -> str | None:
        with self._lock:
            return self._conn.execute(
                "SELECT MAX(created_at) FROM question_sets WHERE course_id = ?", (course_id,)
            ).fetchone()[0]

    def count_questions(self, question_set_id: int) -> int:
        with self._lock:
            cur = self._conn.execute(
                "SELECT COUNT(*) FROM live_questions WHERE question_set_id = ?",
                (question_set_id,),
            )
            return cur.fetchone()[0]
