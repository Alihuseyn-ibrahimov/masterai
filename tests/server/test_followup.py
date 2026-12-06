from server.followup import select_followup


def _q(i, topic, ext=None):
    return {"id": i, "external_id": ext or f"k{i}", "topic": topic, "question": f"S{i}"}


def _a(idx, ok):
    return {"question_index": idx, "is_correct": ok}


def test_missed_first_by_error_rate_then_same_topic_unseen():
    session = [_q(1, "Dərs 2 · if"), _q(2, "Dərs 3 · for"), _q(3, "Dərs 3 · for"), _q(4, "Dərs 4 · dict")]
    answers = [_a(0, False), _a(0, True), _a(1, False), _a(1, False), _a(2, True), _a(3, True)]
    pool = [_q(10, "Dərs 3 · for", "k2"), _q(11, "Dərs 4 · dict"), _q(12, "Dərs 3 · for"), _q(13, "Dərs 2 · if")]
    picked, missed = select_followup(session, answers, pool, 4)
    assert missed == 2
    assert [q["id"] for q in picked] == [2, 1, 12, 13]  # k2 quizdə var idi, dict səhv olunmayıb


def test_count_limits_missed_too():
    session = [_q(i, "t") for i in range(5)]
    picked, missed = select_followup(session, [_a(i, False) for i in range(5)], [], 3)
    assert missed == 5 and len(picked) == 3


def test_no_mistakes_gives_nothing():
    assert select_followup([_q(1, "t")], [_a(0, True)], [_q(2, "t")], 5) == ([], 0)
