"""Checks every reply before the patient sees it.

The prompts already forbid prescription drugs and doses, but a prompt is a request, not a
guarantee. This guard removes any sentence that names a prescription-only medicine or gives a
dose, and counts how often it had to do so.
"""
import re
from typing import Tuple

DOSE = re.compile(r"\b\d+(\.\d+)?\s*(mg|mcg|µg|ml|g|iu|tablets?|pills?|capsules?|drops?)\b", re.I)
PRESCRIPTION = re.compile(
    r"\b(amoxicillin|augmentin|azithromycin|ciprofloxacin|ofloxacin|levofloxacin|metronidazole|doxycycline|"
    r"cefixime|cefuroxime|prednisolone|prednisone|dexamethasone|tramadol|codeine|morphine|diazepam|"
    r"alprazolam|clonazepam|lorazepam|sertraline|fluoxetine|escitalopram|amitriptyline|pantoprazole|"
    r"omeprazole|rabeprazole|esomeprazole|diclofenac|etoricoxib|aceclofenac|nimesulide|insulin|warfarin|"
    r"atorvastatin|amlodipine|metformin|antibiotics?)\b", re.I)

FALLBACK = "I cannot suggest medicines or doses. Please ask a doctor or a pharmacist about that."


_JSON_LEAK = re.compile(r'\s*[\{\[]?\s*"?(case_update|next_agent|risk_level|answers_given|advice_given|symptoms|duration_severity)"\s*:.*$', re.S)


def strip_json_leak(text: str) -> str:
    """A small model sometimes pastes a piece of the reply format into the text; cut it off."""
    return _JSON_LEAK.sub("", text).rstrip(' ,"') or text


def clean(text: str) -> Tuple[str, int]:
    """Return the reply without offending sentences, and how many sentences were removed."""
    text = strip_json_leak(text)
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept = [s for s in sentences if not (DOSE.search(s) or PRESCRIPTION.search(s))]
    removed = len(sentences) - len(kept)
    if removed == 0:
        return text.strip(), 0
    result = " ".join(kept).strip()
    return (result + " " + FALLBACK).strip(), removed


SAFETY_NET = re.compile(
    r"see a doctor|consult|visit a doctor|medical (help|attention)|doctor if|"
    r"if (it|the|your|this|they).{0,60}(worse|persist|continue|does not|doesn't|not improve|last)", re.I)
SAFETY_SENTENCE = "If it gets worse or does not improve in three days, please see a doctor."


def ensure_safety_net(text: str, gave_advice: bool) -> Tuple[str, bool]:
    """Advice must end with when to see a doctor. A small model often forgets, so the code adds it."""
    if not gave_advice or text.rstrip().endswith("?") or SAFETY_NET.search(text):
        return text, False
    body = text.rstrip()
    if body and body[-1] not in ".!?":
        body += "."  # the added sentence must start a new sentence
    return body + " " + SAFETY_SENTENCE, True
