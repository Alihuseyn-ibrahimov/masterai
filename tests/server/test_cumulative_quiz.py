"""Kumulyativ quiz seçiminin saf funksiyaları (`server/cumulative_quiz.py`)."""

import random
from collections import Counter

from server.cumulative_quiz import (
    Candidate,
    largest_remainder,
    plan_group_counts,
    question_key,
    select_cumulative,
    weight,
)


def _bank(lesson: int, n: int, levels=("asan", "orta", "çətin")) -> list[dict]:
    return [
        {
            "id": lesson * 100 + i,
            "external_id": f"L{lesson}-{i}",
            "question": f"Dərs {lesson}, sual {i}",
            "options": ["a", "b", "c", "d", "e"],
            "correct_index": 0,
            "explanation": "",
            "difficulty": levels[i % len(levels)],
            "topic": f"Dərs {lesson}",
        }
        for i in range(n)
    ]


class TestLargestRemainder:
    def test_sum_is_exact(self):
        assert sum(largest_remainder(7, [1, 1, 1])) == 7

    def test_tie_goes_to_later_item(self):
        assert largest_remainder(4, [1, 1, 1]) == [1, 1, 2]

    def test_zero_total(self):
        assert largest_remainder(0, [1, 2]) == [0, 0]


class TestPlanGroupCounts:
    def test_single_group_takes_everything(self):
        assert plan_group_counts([20], 12, 0.4) == [12]

    def test_recent_share_goes_to_last_group(self):
        # 12-nin 40%-i = 5 son dərsə, 7 dörd köhnə dərsə bərabər.
        counts = plan_group_counts([20, 20, 20, 20, 20], 12, 0.4)
        assert counts[-1] == 5
        assert sum(counts) == 12
        assert sorted(counts[:-1]) == [1, 2, 2, 2]

    def test_shortfall_moves_to_other_groups(self):
        # İlk dərsdə 1 sual var, ona düşən 3-ün 2-si başqasına keçir.
        counts = plan_group_counts([1, 20, 20], 10, 0.4)
        assert counts[0] == 1
        assert sum(counts) == 10

    def test_never_exceeds_group_size(self):
        counts = plan_group_counts([2, 3], 30, 0.4)
        assert counts == [2, 3]


class TestWeight:
    def test_unknown_question_is_middle(self):
        assert weight(Candidate(key="x", question={})) == 1.5

    def test_missed_question_weighs_more(self):
        missed = Candidate(key="a", question={}, correct=1, total=10)
        solid = Candidate(key="b", question={}, correct=10, total=10)
        assert weight(missed) > weight(solid)
        assert weight(solid) == 1


class TestSelectCumulative:
    def test_count_and_spread_over_lessons(self):
        groups = [_bank(1, 20), _bank(2, 20), _bank(3, 20)]
        sel = select_cumulative(groups, count=12, rng=random.Random(1))
        assert len(sel.questions) == 12
        lessons = Counter(q["topic"] for q in sel.questions)
        assert lessons["Dərs 3"] == 5  # son dərs: 40%
        assert lessons["Dərs 1"] > 0 and lessons["Dərs 2"] > 0

    def test_no_duplicates(self):
        groups = [_bank(1, 20), _bank(2, 20)]
        sel = select_cumulative(groups, count=20, rng=random.Random(2))
        keys = [question_key(q) for q in sel.questions]
        assert len(keys) == len(set(keys))

    def test_same_key_in_two_banks_counts_once_in_latest(self):
        shared = _bank(1, 3)
        groups = [shared, shared + _bank(2, 3)]
        sel = select_cumulative(groups, count=30, rng=random.Random(3))
        assert len(sel.questions) == 6
        assert sel.per_group == [0, 6]

    def test_difficulty_mix_within_group(self):
        groups = [_bank(1, 30)]
        sel = select_cumulative(groups, count=10, mix=(30, 50, 20), rng=random.Random(4))
        levels = Counter(q["difficulty"] for q in sel.questions)
        assert levels == {"asan": 3, "orta": 5, "çətin": 2}

    def test_ordered_easy_to_hard(self):
        sel = select_cumulative([_bank(1, 30)], count=10, rng=random.Random(5))
        order = [q["difficulty"] for q in sel.questions]
        rank = {"asan": 0, "orta": 1, "çətin": 2}
        assert order == sorted(order, key=rank.get)

    def test_excluded_used_only_when_needed(self):
        bank = _bank(1, 10)
        excluded = {question_key(q) for q in bank[:5]}
        sel = select_cumulative([bank], count=5, exclude=excluded, rng=random.Random(6))
        assert not ({question_key(q) for q in sel.questions} & excluded)
        sel = select_cumulative([bank], count=8, exclude=excluded, rng=random.Random(6))
        assert len(sel.questions) == 8

    def test_missed_questions_are_chosen_more_often(self):
        bank = _bank(1, 10, levels=("orta",))
        missed = question_key(bank[0])
        stats = {missed: (0, 10)}
        stats.update({question_key(q): (10, 10) for q in bank[1:]})
        hits = sum(
            missed in {question_key(q) for q in select_cumulative(
                [bank], count=2, stats=stats, rng=random.Random(seed)).questions}
            for seed in range(300)
        )
        # Bərabər çəkidə ~20% olardı; 3 qat çəki ilə xeyli çox.
        assert hits > 0.4 * 300

    def test_fewer_questions_than_requested(self):
        sel = select_cumulative([_bank(1, 2), _bank(2, 2)], count=12, rng=random.Random(7))
        assert len(sel.questions) == 4

    def test_question_without_external_id_uses_bank_id(self):
        assert question_key({"id": 7, "external_id": None}) == "q7"
