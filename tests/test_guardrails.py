import pytest

from app.guardrails import safeguarding_triggered


@pytest.mark.parametrize("text", [
    "I think a child at one of your homes is being abused",
    "A young person has gone missing",
    "someone is in danger",
    "worried about self-harm",
    "I'm worried a child at one of your homes is being hurt",
    "a young person is being harmed",
    "she keeps getting hit by someone",
    "a girl there is being groomed online",
    "he told me someone touched him",
    "I'm worried about a child in your care",
])
def test_flags_safeguarding_concerns(text):
    assert safeguarding_triggered(text)


@pytest.mark.parametrize("text", [
    "What services do you offer?",
    "I'm missing your phone number",
    "How do I apply for a job?",
    "",
])
def test_ignores_normal_questions(text):
    assert not safeguarding_triggered(text)
