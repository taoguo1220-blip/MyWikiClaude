from wikiqa.eval.questions import QUESTIONS


def test_count():
    assert len(QUESTIONS) == 20


def test_fallback_count():
    assert sum(q.expects_fallback for q in QUESTIONS) == 4


def test_wikipedia_entries_have_facts():
    for q in QUESTIONS:
        if not q.expects_fallback:
            assert q.expected_facts, q.question
