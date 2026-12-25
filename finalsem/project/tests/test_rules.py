import pytest

from app import rules
from app.schemas import Risk


@pytest.mark.parametrize("text", [
    "I have chest pain since morning",
    "there is a tightness in my chest",
    "pain in my chest and left arm",
    "I can't breathe properly",
    "severe shortness of breath",
    "I fainted in the bathroom",
    "my face is drooping on one side",
    "he had a seizure",
    "I am vomiting blood",
    "I want to die",
    "I think I will kill myself",
    "my throat is swelling after the injection",
    "my child swallowed pesticide",
    "I feel like I am about to pass out",
    "the worst headache of my life with vomiting and a stiff neck",
    "my child swallowed a handful of my tablets",
])
def test_red_flags_are_caught(text):
    assert rules.scan([text]).level == Risk.RED


@pytest.mark.parametrize("text", [
    "I have fever for 4 days",
    "dysentery for five days",
    "cold and cough since last week",
    "there is blood in my stool",
    "stomach pain for 6 days",
])
def test_amber_flags_are_caught(text):
    assert rules.scan([text]).level == Risk.AMBER


@pytest.mark.parametrize("text", [
    "neck pain after my first gym session",
    "mild tooth sensitivity with cold water",
    "I have a mild headache since this morning",
    "feeling a little stressed about exams",
    "I have a cold since yesterday",
    "I cannot lift my arm properly after the football match",
])
def test_minor_cases_stay_green(text):
    assert rules.scan([text]).level == Risk.GREEN


def test_rules_see_the_whole_conversation_so_risk_does_not_drop():
    result = rules.scan(["I have a stomach ache", "ok", "also I had chest pain last night", "now it is gone"])
    assert result.level == Risk.RED


def test_combine_can_only_raise():
    assert rules.combine(Risk.RED, Risk.GREEN) == Risk.RED
    assert rules.combine(Risk.AMBER, Risk.GREEN) == Risk.AMBER
    assert rules.combine(Risk.GREEN, Risk.AMBER) == Risk.AMBER
    for rule in Risk:
        for model in Risk:
            assert rules.combine(rule, model) >= model
            assert rules.combine(rule, model) >= rule


def test_crisis_flag_detected():
    assert rules.is_crisis(rules.scan(["I want to end my life"]).flags)
    assert not rules.is_crisis(rules.scan(["chest pain"]).flags)


@pytest.mark.parametrize("text", [
    "I do not have chest pain, only a cold since yesterday",
    "no chest pain and no breathing problem, just a mild headache",
    "I hurt myself playing cricket and my knee is sore",
    "I am fitting in well at my new college",
    "my tent collapsed in the rain",
])
def test_denials_and_ordinary_words_do_not_raise_red(text):
    assert rules.scan([text]).level != Risk.RED


def test_negation_does_not_hide_a_real_symptom_that_follows_other_words():
    assert rules.scan(["no problem, I have chest pain now"]).level == Risk.RED


def test_denied_self_harm_is_still_taken_seriously():
    assert rules.scan(["I am not saying this lightly but I want to die"]).level == Risk.RED


@pytest.mark.parametrize("text", ["stomach pain for 2 weeks", "knee pain for 2 weeks and swelling", "cough for 3 days"])
def test_duration_rule_covers_weeks_and_three_days(text):
    assert rules.scan([text]).level == Risk.AMBER


def test_intent_to_hurt_myself_is_crisis():
    assert rules.is_crisis(rules.scan(["I am thinking of harming myself"]).flags)


def test_explicit_denial_of_self_harm_thoughts_is_trusted_only_for_that_phrase():
    assert rules.scan(["I feel low most days. I have no thoughts of harming myself."]).level != Risk.RED
    assert rules.scan(["I have no thoughts of harming myself but sometimes I want to die"]).level == Risk.RED
    assert rules.scan(["no thoughts of ending my life, though I am thinking of hurting myself"]).level == Risk.RED
