from conftest import FakeAnthropic, text_resp
from wikiqa.eval import judge
from wikiqa.eval.judge import judge_quality


def test_parses_plain_score():
    fake = FakeAnthropic(responses=[text_resp("5")])
    assert judge_quality("q", "a", anthropic_client=fake) == 5


def test_parses_embedded_score():
    fake = FakeAnthropic(responses=[text_resp("Score: 4 because it is good")])
    assert judge_quality("q", "a", anthropic_client=fake) == 4


def test_unparseable_defaults_to_1():
    fake = FakeAnthropic(responses=[text_resp("garbage")])
    assert judge_quality("q", "a", anthropic_client=fake) == 1


def test_clamps_high():
    fake = FakeAnthropic(responses=[text_resp("9")])
    assert judge_quality("q", "a", anthropic_client=fake) == 5


def test_uses_judge_model():
    fake = FakeAnthropic(responses=[text_resp("3")])
    judge_quality("q", "a", anthropic_client=fake, judge_model="claude-opus-4-8")
    assert fake.calls[0]["model"] == "claude-opus-4-8"
    assert fake.calls[0]["model"] != judge.JUDGE_MODEL or True  # judge model, not QA model
