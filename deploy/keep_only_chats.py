#!/usr/bin/env python3
"""Saytda yalnız seçilmiş qrup(lar) qalsın: qalan QRUP çatlarını və onlara bağlı
hər şeyi silir (2026-12-07, istifadəçi: «yalnız Afina qrupu olsun»).

NİYƏ SKRİPT, MİQRASİYA DEYİL: silmə geri qaytarılmır (yalnız backup-dan), ona görə
servis start-ında və ya `rebuild_droplet.sh`-da sükutla işləməməlidir. Əl ilə,
iki addımla işlədilir: əvvəl GÖSTƏR, sonra `--apply`.

Nə silinir (hər silinən qrup üçün):
  chats/chat_members, qoşulma istəkləri, çat mesajları, köhnə çat materialları
  (+ onların sualları və cavabları, çat quiz sessiyası), dərslər (+ davamiyyət,
  transkript, şəxsi qeyd), ev tapşırıqları (+ cəhdlər, cavablar, yazılı cavablar,
  müzakirə), canlı sessiyalar (+ iştirakçılar, cavablar), ödəniş məbləğləri və
  qeydləri, flashcard dərcləri. Konspekt SİLİNMİR, sadəcə dərcdən çıxarılır
  (konspekt banka məxsusdur).

Nə silinMİR: birbaşa (direct) çatlar, istifadəçi hesabları, kurslar, xərclər,
sual bankları - `--delete-banks` (yalnız silinən qruplarda işlənən banklar) və
`--delete-bank-ids` (açıq ID siyahısı) verilmədikcə.

Qorunan qrup `--keep` ilə ad üzrə (böyük/kiçik hərf fərqi yoxdur, hissə uyğunluğu)
və ya `--keep-id` ilə seçilir. Ad BİR qrupa uyğun gəlmirsə (0 və ya 2+) skript heç
nə etmir və qrupların siyahısını çap edir.

İstifadə (VPS-də):

    cd /opt/masterai
    .venv/bin/python deploy/keep_only_chats.py --keep Afina              # göstər
    systemctl stop masterai masterai-bot
    .venv/bin/python deploy/keep_only_chats.py --keep Afina --apply      # sil
    systemctl start masterai masterai-bot

Baza yolları `--env-file`-dan (defolt `/opt/masterai/.env`) `*_DB_PATH` sətirləri
ilə oxunur; olmayan dəyişən üçün `--data-dir/<ad>.db`. `--apply` silmədən əvvəl
HƏR bazanın sqlite `backup` API-si ilə surətini `--backup-dir`-ə yazır.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

# env dəyişəni -> defolt fayl adı (server/app.py ilə eyni)
DBS = {
    "chats": ("CHATS_DB_PATH", "chats.db"),
    "join_requests": ("CHAT_JOIN_REQUESTS_DB_PATH", "chat_join_requests.db"),
    "messages": ("MESSAGES_DB_PATH", "messages.db"),
    "materials": ("MATERIALS_DB_PATH", "materials.db"),
    "questions": ("QUESTIONS_DB_PATH", "questions.db"),
    "quiz_sessions": ("QUIZ_SESSIONS_DB_PATH", "quiz_sessions.db"),
    "quiz_attempts": ("QUIZ_ATTEMPTS_DB_PATH", "quiz_attempts.db"),
    "question_sets": ("QUESTION_SETS_DB_PATH", "question_sets.db"),
    "live_sessions": ("LIVE_SESSIONS_DB_PATH", "live_sessions.db"),
    "homework": ("HOMEWORK_DB_PATH", "homework.db"),
    "summaries": ("SUMMARIES_DB_PATH", "summaries.db"),
    "lessons": ("LESSONS_DB_PATH", "lessons.db"),
    "payments": ("PAYMENTS_DB_PATH", "payments.db"),
}


def read_env_file(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.is_file():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        # `.env`-də sətir sonu şərhləri var (`... # canlı sinif sessiyası`)
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        env[key.strip()] = value
    return env


def resolve_paths(env: dict[str, str], data_dir: Path) -> dict[str, Path]:
    return {name: Path(env.get(var) or data_dir / default) for name, (var, default) in DBS.items()}


class Db:
    """Bir sqlite faylı. Fayl yoxdursa bütün sorğular boş qaytarır."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.conn = sqlite3.connect(path) if path.is_file() else None
        if self.conn is not None:
            self.conn.row_factory = sqlite3.Row

    def has(self, table: str, column: str | None = None) -> bool:
        if self.conn is None:
            return False
        cols = [r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")]
        return bool(cols) and (column is None or column in cols)

    def rows(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        if self.conn is None:
            return []
        return self.conn.execute(sql, params).fetchall()

    def ids(self, table: str, column: str, values: set[int], select: str = "id") -> set[int]:
        if not values or not self.has(table, column):
            return set()
        marks = ",".join("?" * len(values))
        return {
            r[0]
            for r in self.rows(f"SELECT {select} FROM {table} WHERE {column} IN ({marks})", tuple(values))
            if r[0] is not None
        }

    def count(self, table: str, column: str, values: set[int]) -> int:
        if not values or not self.has(table, column):
            return 0
        marks = ",".join("?" * len(values))
        return self.rows(f"SELECT COUNT(*) FROM {table} WHERE {column} IN ({marks})", tuple(values))[0][0]

    def delete(self, table: str, column: str, values: set[int]) -> int:
        if not values or not self.has(table, column):
            return 0
        marks = ",".join("?" * len(values))
        return self.conn.execute(f"DELETE FROM {table} WHERE {column} IN ({marks})", tuple(values)).rowcount


def open_all(paths: dict[str, Path]) -> dict[str, Db]:
    return {name: Db(path) for name, path in paths.items()}


def group_chats(dbs: dict[str, Db]) -> list[dict]:
    chats = dbs["chats"]
    if not chats.has("chats"):
        return []
    out = []
    for r in chats.rows("SELECT id, name, kind, course_id, created_at FROM chats WHERE kind = 'group' ORDER BY id"):
        members = chats.rows("SELECT COUNT(*) FROM chat_members WHERE chat_id = ?", (r["id"],))[0][0]
        out.append({**dict(r), "members": members})
    return out


def pick_keep(groups: list[dict], names: list[str], ids: list[int]) -> tuple[set[int], str | None]:
    keep: set[int] = set()
    known = {g["id"] for g in groups}
    for chat_id in ids:
        if chat_id not in known:
            return set(), f"--keep-id {chat_id}: belə qrup yoxdur"
        keep.add(chat_id)
    for name in names:
        hits = [g for g in groups if name.casefold() in (g["name"] or "").casefold()]
        if len(hits) != 1:
            found = ", ".join(f"#{g['id']} «{g['name']}»" for g in hits) or "heç biri"
            return set(), f"--keep «{name}» bir qrupa uyğun gəlmir ({found}) - --keep-id ilə seç"
        keep.add(hits[0]["id"])
    if not keep:
        return set(), "qorunan qrup verilməyib (--keep və ya --keep-id)"
    return keep, None


def related(dbs: dict[str, Db], chat_ids: set[int]) -> dict[str, set[int]]:
    """Çatlara bağlı obyektlərin ID-ləri."""
    lessons = dbs["lessons"].ids("lessons", "chat_id", chat_ids)
    assignments = dbs["homework"].ids("homework_assignments", "chat_id", chat_ids)
    sessions = dbs["live_sessions"].ids("live_sessions", "chat_id", chat_ids)
    materials = dbs["materials"].ids("materials", "chat_id", chat_ids)
    banks = (
        dbs["lessons"].ids("lessons", "chat_id", chat_ids, select="question_set_id")
        | dbs["homework"].ids("homework_assignments", "chat_id", chat_ids, select="question_set_id")
        | dbs["live_sessions"].ids("live_sessions", "chat_id", chat_ids, select="question_set_id")
        | dbs["summaries"].ids("summaries", "chat_id", chat_ids, select="question_set_id")
        | dbs["question_sets"].ids("flashcard_publications", "chat_id", chat_ids, select="question_set_id")
    )
    return {
        "lessons": lessons,
        "assignments": assignments,
        "attempts": dbs["homework"].ids("homework_attempts", "assignment_id", assignments),
        "sessions": sessions,
        "materials": materials,
        "questions": dbs["questions"].ids("questions", "material_id", materials),
        "banks": banks,
    }


def all_banks(dbs: dict[str, Db]) -> list[sqlite3.Row]:
    qs = dbs["question_sets"]
    if not qs.has("question_sets"):
        return []
    return qs.rows(
        "SELECT q.id, q.title, q.subject, q.material_kind, q.status, "
        "(SELECT COUNT(*) FROM live_questions l WHERE l.question_set_id = q.id) AS n "
        "FROM question_sets q ORDER BY q.id"
    )


def plan(dbs: dict[str, Db], drop: set[int], keep: set[int]) -> dict:
    rel = related(dbs, drop)
    kept_banks = related(dbs, keep)["banks"]
    return {
        "rel": rel,
        "kept_banks": kept_banks,
        "only_dropped_banks": rel["banks"] - kept_banks,
    }


def print_report(dbs: dict[str, Db], groups: list[dict], keep: set[int], drop: set[int], p: dict, bank_ids: set[int]) -> None:
    print("Qruplar:")
    for g in groups:
        mark = "SAXLANIR" if g["id"] in keep else "SİLİNİR "
        print(f"  [{mark}] #{g['id']:<4} «{g['name']}»  üzv: {g['members']}, kurs #{g['course_id']}")
    rel = p["rel"]
    d = dbs
    print("\nSilinən qruplarda:")
    lines = [
        ("üzvlük", d["chats"].count("chat_members", "chat_id", drop)),
        ("qoşulma istəyi", d["join_requests"].count("chat_join_requests", "chat_id", drop)),
        ("çat mesajı", d["messages"].count("messages", "chat_id", drop)),
        ("dərs", len(rel["lessons"])),
        ("davamiyyət sətri", d["lessons"].count("lesson_attendance", "lesson_id", rel["lessons"])),
        ("ev tapşırığı", len(rel["assignments"])),
        ("tapşırıq cəhdi", len(rel["attempts"])),
        ("canlı sessiya", len(rel["sessions"])),
        ("ödəniş qeydi", d["payments"].count("payment_records", "chat_id", drop)),
        ("köhnə çat materialı", len(rel["materials"])),
        ("dərcdən çıxan konspekt", d["summaries"].count("summaries", "chat_id", drop)),
    ]
    for label, n in lines:
        print(f"  {label:<24} {n}")

    banks = all_banks(dbs)
    if banks:
        print("\nSual bankları (silinmir, yalnız --delete-banks / --delete-bank-ids ilə):")
        for b in banks:
            if b["id"] in bank_ids:
                tag = "SİLİNİR "
            elif b["id"] in p["kept_banks"]:
                tag = "saxlanan qrupda"
            elif b["id"] in p["only_dropped_banks"]:
                tag = "yalnız silinən qrupda"
            else:
                tag = "heç bir qrupa bağlı deyil"
            print(f"  #{b['id']:<4} «{b['title']}» ({b['subject']}, {b['material_kind']}, {b['n']} sual) - {tag}")


def backup(dbs: dict[str, Db], backup_dir: Path) -> None:
    backup_dir.mkdir(parents=True, exist_ok=True)
    for name, db in dbs.items():
        if db.conn is None:
            continue
        target = sqlite3.connect(backup_dir / db.path.name)
        with target:
            db.conn.backup(target)
        target.close()
    print(f"\nBackup: {backup_dir}")


def apply(dbs: dict[str, Db], drop: set[int], p: dict, bank_ids: set[int]) -> dict[str, int]:
    rel = p["rel"]
    d = dbs
    n: dict[str, int] = {}

    def run(label: str, db: str, table: str, column: str, values: set[int]) -> None:
        n[label] = n.get(label, 0) + d[db].delete(table, column, values)

    run("chat_members", "chats", "chat_members", "chat_id", drop)
    run("chats", "chats", "chats", "id", drop)
    run("chat_join_requests", "join_requests", "chat_join_requests", "chat_id", drop)
    run("messages", "messages", "messages", "chat_id", drop)
    run("quiz_attempts", "quiz_attempts", "quiz_attempts", "question_id", rel["questions"])
    run("questions", "questions", "questions", "id", rel["questions"])
    run("materials", "materials", "materials", "id", rel["materials"])
    run("chat_quiz_sessions", "quiz_sessions", "chat_quiz_sessions", "chat_id", drop)
    for t in ("lesson_attendance", "lesson_transcripts", "lesson_notes"):
        run(t, "lessons", t, "lesson_id", rel["lessons"])
    run("lessons", "lessons", "lessons", "id", rel["lessons"])
    run("homework_answers", "homework", "homework_answers", "attempt_id", rel["attempts"])
    run("homework_open_answers", "homework", "homework_open_answers", "assignment_id", rel["assignments"])
    run("homework_discussion_messages", "homework", "homework_discussion_messages", "assignment_id", rel["assignments"])
    run("homework_attempts", "homework", "homework_attempts", "id", rel["attempts"])
    run("homework_assignments", "homework", "homework_assignments", "id", rel["assignments"])
    run("live_answers", "live_sessions", "live_answers", "session_id", rel["sessions"])
    run("live_participants", "live_sessions", "live_participants", "session_id", rel["sessions"])
    run("live_sessions", "live_sessions", "live_sessions", "id", rel["sessions"])
    run("payment_fees", "payments", "payment_fees", "chat_id", drop)
    run("payment_records", "payments", "payment_records", "chat_id", drop)
    run("flashcard_publications", "question_sets", "flashcard_publications", "chat_id", drop)

    sm = d["summaries"]
    if drop and sm.has("summaries", "chat_id"):
        marks = ",".join("?" * len(drop))
        n["summaries_unpublished"] = sm.conn.execute(
            f"UPDATE summaries SET chat_id = NULL, published_at = NULL WHERE chat_id IN ({marks})", tuple(drop)
        ).rowcount

    if bank_ids:
        qs = d["question_sets"]
        cards = qs.ids("flashcards", "question_set_id", bank_ids)
        run("flashcard_reviews", "question_sets", "flashcard_reviews", "flashcard_id", cards)
        for t in (
            "flashcards", "flashcard_jobs", "flashcard_publications", "open_questions",
            "open_question_jobs", "question_reviews", "question_set_reviews", "live_questions",
        ):
            run(t, "question_sets", t, "question_set_id", bank_ids)
        run("question_sets", "question_sets", "question_sets", "id", bank_ids)
        run("summaries", "summaries", "summaries", "question_set_id", bank_ids)

    for db in d.values():
        if db.conn is not None:
            db.conn.commit()
    return n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--keep", action="append", default=[], help="saxlanan qrupun adı (hissə, təkrarlana bilər)")
    ap.add_argument("--keep-id", action="append", type=int, default=[], help="saxlanan qrupun ID-si")
    ap.add_argument("--env-file", type=Path, default=Path("/opt/masterai/.env"))
    ap.add_argument("--data-dir", type=Path, default=Path("/opt/masterai/data"))
    ap.add_argument("--backup-dir", type=Path, default=None)
    ap.add_argument("--delete-banks", action="store_true", help="yalnız silinən qruplarda işlənən bankları da sil")
    ap.add_argument("--delete-bank-ids", default="", help="vergüllə bank ID-ləri (məs. 3,7)")
    ap.add_argument("--apply", action="store_true", help="həqiqətən sil (yoxsa yalnız göstərir)")
    args = ap.parse_args(argv)

    dbs = open_all(resolve_paths(read_env_file(args.env_file), args.data_dir))
    if dbs["chats"].conn is None:
        print(f"Çat bazası tapılmadı: {dbs['chats'].path}", file=sys.stderr)
        return 2
    groups = group_chats(dbs)
    keep, error = pick_keep(groups, args.keep, args.keep_id)
    if error:
        print(f"DAYANDI: {error}\n", file=sys.stderr)
        for g in groups:
            print(f"  #{g['id']:<4} «{g['name']}»  üzv: {g['members']}", file=sys.stderr)
        return 2
    drop = {g["id"] for g in groups} - keep

    p = plan(dbs, drop, keep)
    try:
        bank_ids = {int(x) for x in args.delete_bank_ids.split(",") if x.strip()}
    except ValueError:
        print("--delete-bank-ids yalnız rəqəm olmalıdır", file=sys.stderr)
        return 2
    if args.delete_banks:
        bank_ids |= p["only_dropped_banks"]
    clash = bank_ids & p["kept_banks"]
    if clash:
        print(f"DAYANDI: bu banklar saxlanan qrupda işlənir: {sorted(clash)}", file=sys.stderr)
        return 2

    print_report(dbs, groups, keep, drop, p, bank_ids)
    if not args.apply:
        print("\nHeç nə silinmədi. Silmək üçün eyni əmri --apply ilə işlət.")
        return 0
    if not drop and not bank_ids:
        print("\nSilinəcək heç nə yoxdur.")
        return 0

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    backup(dbs, args.backup_dir or Path(f"/var/backups/masterai/before-keep-only-{stamp}"))
    done = apply(dbs, drop, p, bank_ids)
    print("\nSilindi:")
    for label, count in done.items():
        if count:
            print(f"  {label:<30} {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
