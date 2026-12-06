"""Quizdən sonra səhvlərdən ev tapşırığı (2026-12-06).

Sinif quizində səhv cavablanmış suallar (ən çox səhv olunan əvvəl) yenidən
verilir, qalan yer HƏMİN mövzuların quizdə OLMAYAN suallarından (dərs
bankları) dolur: tələbə eyni sualı əzbərləməsin, mövzunu təkrarlasın.
Saf funksiya - store-lara toxunmur.
"""

from __future__ import annotations

from collections import Counter

from .cumulative_quiz import question_key

MIN_QUESTIONS = 3


def select_followup(session_questions: list[dict], answers: list[dict], pool: list[dict],
                    count: int) -> tuple[list[dict], int]:
    """(seçilmiş suallar, səhv olunan sual sayı)."""
    wrong: Counter[int] = Counter()
    total: Counter[int] = Counter()
    for answer in answers:
        total[answer["question_index"]] += 1
        if not answer["is_correct"]:
            wrong[answer["question_index"]] += 1
    missed_idx = sorted((i for i in wrong if 0 <= i < len(session_questions)),
                        key=lambda i: (-wrong[i] / total[i], -wrong[i], i))
    missed = [session_questions[i] for i in missed_idx]
    picked = missed[:count]

    topics = {q.get("topic") for q in missed if q.get("topic")}
    seen = {question_key(q) for q in session_questions}
    for question in pool:
        if len(picked) >= count:
            break
        key = question_key(question)
        if question.get("topic") in topics and key not in seen:
            picked.append(question)
            seen.add(key)
    return picked, len(missed)
