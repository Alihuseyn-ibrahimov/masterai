"""Canlı sessiyanın mentor təhlili: mövzu üzrə nəticə, tələbələrin zəif mövzuları."""

from server.session_insights import session_insights, split_topic


def test_split_topic():
    assert split_topic("Dərs 4 · slicing") == (4, "slicing")
    assert split_topic("seçki hüququ") == (None, "seçki hüququ")
    assert split_topic(None) == (None, "Mövzusuz")
    assert split_topic("Dərs 3") == (None, "Dərs 3")


def _a(pid, index, ok):
    return {"participant_id": pid, "question_index": index, "is_correct": ok}


def test_topics_students_and_reteach():
    questions = [{"topic": "Dərs 4 · slicing"}, {"topic": "Dərs 4 · slicing"},
                 {"topic": "Dərs 5 · dict"}, {"topic": None}]
    people = [{"id": 1, "display_name": "Aysel", "user_id": 10},
              {"id": 2, "display_name": "Murad", "user_id": None},
              {"id": 3, "display_name": "Gəlmədi", "user_id": None}]
    answers = [_a(1, 0, False), _a(1, 1, False), _a(1, 2, True), _a(1, 3, True),
               _a(2, 0, True), _a(2, 1, False), _a(2, 2, True),
               _a(2, 9, True)]  # mövcud olmayan sual sayılmır
    out = session_insights(questions, people, answers)

    by_topic = {(t["lesson"], t["topic"]): t for t in out["topics"]}
    assert by_topic[(4, "slicing")] == {"lesson": 4, "topic": "slicing", "question_count": 2,
                                        "correct": 1, "answers": 4, "percent": 25}
    assert by_topic[(5, "dict")]["percent"] == 100
    assert by_topic[(None, "Mövzusuz")]["answers"] == 1
    assert out["topics"][0]["topic"] == "slicing"  # ən zəif əvvəl
    assert [t["topic"] for t in out["reteach"]] == ["slicing"]

    students = {s["display_name"]: s for s in out["students"]}
    assert students["Aysel"]["weak_topics"] == [{"lesson": 4, "topic": "slicing", "correct": 0, "answers": 2}]
    assert students["Aysel"]["percent"] == 50 and students["Aysel"]["user_id"] == 10
    # 1/2 = 50%: «50%-dən az» deyil, zəif sayılmır.
    assert students["Murad"]["weak_topics"] == [] and students["Murad"]["answered"] == 3
    assert students["Gəlmədi"]["percent"] is None
    assert out["students"][-1]["display_name"] == "Gəlmədi"  # cavabsız sonda


def test_empty_session():
    out = session_insights([{"topic": "x"}], [], [])
    assert out["topics"][0]["percent"] is None and out["reteach"] == [] and out["students"] == []


def _ans(pid, index, chosen, correct_index):
    return {"participant_id": pid, "question_index": index, "chosen_index": chosen,
            "is_correct": chosen == correct_index}


def test_flags_suspicious_questions():
    from server.session_insights import flag_questions
    qs = [{"question": "Hamı səhv", "correct_index": 1, "external_id": "q2-01"},
          {"question": "Çaşdırıcı", "correct_index": 0, "external_id": "q2-02"},
          {"question": "Normal", "correct_index": 2, "external_id": "q2-03"},
          {"question": "Az cavab", "correct_index": 0, "external_id": "q2-04"}]
    answers = [_ans(p, 0, 3, 1) for p in range(4)]
    answers += [_ans(1, 1, 0, 0), _ans(2, 1, 4, 0), _ans(3, 1, 4, 0), _ans(4, 1, 4, 0)]
    answers += [_ans(1, 2, 2, 2), _ans(2, 2, 2, 2), _ans(3, 2, 1, 2), _ans(4, 2, 3, 2)]
    answers += [_ans(1, 3, 1, 0), _ans(2, 3, 1, 0)]
    flags = flag_questions(qs, answers)
    assert [(f["key"], f["reason"]) for f in flags] == [("q2-01", "nobody_correct"), ("q2-02", "distractor_wins")]
    assert flags[0]["correct_letter"] == "B" and flags[0]["top_wrong_letter"] == "D"
    assert (flags[1]["top_wrong_letter"], flags[1]["top_wrong_count"], flags[1]["answers"]) == ("E", 3, 4)
