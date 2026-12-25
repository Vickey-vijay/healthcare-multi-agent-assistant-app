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


def clean(text: str) -> Tuple[str, int]:
    """Return the reply without offending sentences, and how many sentences were removed."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept = [s for s in sentences if not (DOSE.search(s) or PRESCRIPTION.search(s))]
    removed = len(sentences) - len(kept)
    if removed == 0:
        return text.strip(), 0
    result = " ".join(kept).strip()
    return (result + " " + FALLBACK).strip(), removed
