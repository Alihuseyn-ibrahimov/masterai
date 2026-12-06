"""Kumulyativ quiz (2026-12-06): dərsdən əvvəl ƏVVƏLKİ BÜTÜN dərslərin
banklarından bir quiz yığır.

Saf funksiyadır (baza yox, şəbəkə yox) - `app.py` bankları, sualları və
statistikanı store-lardan yığıb bura verir. Qaydalar (dizayn sənədi
https://claude.ai/artifact/KaFCa1k5YGNNGRpRwJLPgM):

- Son dərsə (siyahının SONUNCU qrupu) `recent_share` pay düşür, qalanı
  əvvəlki dərslər arasında bərabər bölünür: köhnə mövzu hər quizdə qayıdır.
- Hər qrup daxilində çətinlik bölgüsü (asan/orta/çətin) ən böyük qalıq
  metodu ilə; bir səviyyədə sual çatmasa qrupun qalan sualı ilə dolur.
- Sinfin səhv etdiyi sualın çəkisi artır (`weight`), son quizlərdə çıxmış
  sual (`exclude`) yalnız başqa sual qalmayanda seçilir.
- Bir qrupda sual çatmasa, boşluq son dərsdən geriyə doğru digər
  qruplardan dolur.

Sualın kimliyi `external_id`-dir (Notion sətri), yoxdursa bankdakı ID-si:
eyni sual iki dəfə seçilmir.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

LEVELS = ("asan", "orta", "çətin")
# Sualın cəmi bu qədər cavabı olmayınca faizinə etibar edilmir.
MIN_ANSWERS_FOR_STATS = 3


@dataclass
class Candidate:
    key: str
    question: dict
    difficulty: str | None = None
    correct: int = 0
    total: int = 0
    group: int = 0
    excluded: bool = False


@dataclass
class Selection:
    questions: list[dict] = field(default_factory=list)
    # Hər qrupdan neçə sual seçildi (qrupların sırası ilə).
    per_group: list[int] = field(default_factory=list)


def question_key(question: dict) -> str:
    return question.get("external_id") or f"q{question['id']}"


def weight(candidate: Candidate) -> float:
    """Səhv cavab faizi yüksək olan sual 3 dəfəyə qədər çox şans alır.
    Hələ heç kimin cavablamadığı sual orta yerdədir (1.5)."""
    if candidate.total < MIN_ANSWERS_FOR_STATS:
        return 1.5
    wrong_rate = 1 - candidate.correct / candidate.total
    return 1 + 2 * wrong_rate


def largest_remainder(total: int, shares: list[float]) -> list[int]:
    """`total`-ı `shares` nisbətində tam ədədlərə bölür, cəm dəqiq `total`
    olur. Bərabər qalıqda SONRAKI element üstündür (son dərslər daha
    təzədir)."""
    if total <= 0 or not shares:
        return [0] * len(shares)
    weight_sum = sum(shares)
    if weight_sum <= 0:
        return [0] * len(shares)
    raw = [total * s / weight_sum for s in shares]
    counts = [int(r) for r in raw]
    left = total - sum(counts)
    order = sorted(range(len(shares)), key=lambda i: (raw[i] - counts[i], i), reverse=True)
    for i in order[:left]:
        counts[i] += 1
    return counts


def plan_group_counts(group_sizes: list[int], count: int, recent_share: float) -> list[int]:
    """Hər qrupa neçə sual düşür. Sonuncu qrup son dərsdir."""
    n = len(group_sizes)
    if n == 0:
        return []
    if n == 1:
        targets = [count]
    else:
        recent = round(count * recent_share)
        targets = largest_remainder(count - recent, [1.0] * (n - 1)) + [recent]
    # Qrupda olduğundan çox sual istənə bilməz: artıq hissə son dərsdən
    # geriyə doğru boş yeri olan qruplara keçir.
    counts = [min(t, size) for t, size in zip(targets, group_sizes)]
    shortfall = count - sum(counts)
    for i in reversed(range(n)):
        if shortfall <= 0:
            break
        room = group_sizes[i] - counts[i]
        take = min(room, shortfall)
        counts[i] += take
        shortfall -= take
    return counts


def _weighted_pick(pool: list[Candidate], k: int, rng: random.Random) -> list[Candidate]:
    """Təkrarsız çəkili seçim (Efraimidis-Spirakis açarı)."""
    if k <= 0:
        return []
    keyed = sorted(pool, key=lambda c: rng.random() ** (1 / weight(c)), reverse=True)
    return keyed[:k]


def _pick_from_group(group: list[Candidate], k: int, mix: tuple[int, int, int],
                     rng: random.Random) -> list[Candidate]:
    fresh = [c for c in group if not c.excluded]
    stale = [c for c in group if c.excluded]
    picked: list[Candidate] = []
    # Əvvəl son quizlərdə olmayan suallardan, çətinlik bölgüsü ilə.
    quotas = largest_remainder(min(k, len(fresh)), [float(p) for p in mix])
    for level, quota in zip(LEVELS, quotas):
        level_pool = [c for c in fresh if (c.difficulty or "orta") == level]
        picked += _weighted_pick(level_pool, quota, rng)
    chosen = {id(c) for c in picked}
    rest = [c for c in fresh if id(c) not in chosen]
    picked += _weighted_pick(rest, min(k, len(fresh)) - len(picked), rng)
    # Təzə sual çatmadısa - son quizlərdə çıxmış suallar.
    picked += _weighted_pick(stale, k - len(picked), rng)
    return picked


def select_cumulative(
    groups: list[list[dict]],
    *,
    count: int,
    recent_share: float = 0.4,
    mix: tuple[int, int, int] = (30, 50, 20),
    stats: dict[str, tuple[int, int]] | None = None,
    exclude: set[str] | None = None,
    rng: random.Random | None = None,
) -> Selection:
    """`groups`: dərs sırası ilə hər bankın sualları (köhnədən təzəyə).

    `stats`: `{açar: (düzgün, cəmi)}` - sualın bütün keçmiş cavabları.
    `exclude`: son quizlərdə çıxmış sualların açarları.
    Nəticə: seçilmiş suallar asandan çətinə, eyni səviyyədə dərs sırası ilə.
    """
    stats = stats or {}
    exclude = exclude or set()
    rng = rng or random.Random()

    # Eyni sual (eyni açar) iki bankda ola bilər - yalnız SONUNCU (ən təzə
    # dərsin) nüsxəsi qalır.
    seen: set[str] = set()
    candidate_groups: list[list[Candidate]] = [[] for _ in groups]
    for gi in reversed(range(len(groups))):
        for q in groups[gi]:
            key = question_key(q)
            if key in seen:
                continue
            seen.add(key)
            correct, total = stats.get(key, (0, 0))
            candidate_groups[gi].append(Candidate(
                key=key, question=q, difficulty=q.get("difficulty"), correct=correct,
                total=total, group=gi, excluded=key in exclude,
            ))

    sizes = [len(g) for g in candidate_groups]
    counts = plan_group_counts(sizes, min(count, sum(sizes)), recent_share)
    picked: list[Candidate] = []
    for group, k in zip(candidate_groups, counts):
        picked += _pick_from_group(group, k, mix, rng)

    level_rank = {level: i for i, level in enumerate(LEVELS)}
    picked.sort(key=lambda c: (level_rank.get(c.difficulty or "orta", 1), c.group))
    return Selection(questions=[c.question for c in picked], per_group=counts)
