"""The red-flag rule layer.

It runs before the model on all the patient's messages so far, and it can only RAISE the risk
level. The final level is max(rule level, model level), so a dangerous symptom is never played
down by the model.

A symptom that the patient clearly denies ("I do not have chest pain") is ignored for the medical
patterns, but never for the self-harm pattern: a denial there is not trusted.
"""
import re
from dataclasses import dataclass, field
from typing import List

from .schemas import Risk

# (flag name, pattern). Patterns are deliberately broad: a false alarm costs a hospital visit
# advice, a missed emergency costs far more.
_CRISIS = ("self-harm or suicide",
           r"\b(kill\s+myself|end\s+my\s+life|suicid\w*|want\s+to\s+die|wish\s+i\s+(was|were)\s+dead|"
           r"(want|going|plan|planning|thinking|trying)\s+(to\s+|of\s+)?(hurt|harm|cut)(ting|ing)?\s+myself|"
           r"harming\s+myself|self[- ]?harm|no\s+reason\s+to\s+live)\b")

_RED = [
    ("chest pain", r"\b(chest|heart)\s*(pain|pressure|tightness|discomfort)\b|\bpain\s+(in|around)\s+(my\s+|the\s+)?chest\b|\btight(ness)?\s+in\s+(my\s+|the\s+)?chest\b|\bchest\s+(is\s+)?(hurting|paining|heavy)\b|\b(pressure|weight|heaviness)\s+(on|in)\s+(my\s+|the\s+)?chest\b"),
    ("severe breathlessness", r"\b(can'?t|cannot|unable to)\s+breathe\b|\b(severe|extreme|sudden)\s+(breathless|shortness of breath)|\bdifficulty\s+(in\s+)?breathing\b|\bgasping\s+for\s+(air|breath)\b|\bbreathless(ness)?\s+(at rest|while resting)\b"),
    ("loss of consciousness", r"\b(fainted|passed out|unconscious|blacked out)\b|\b(about to|going to|might|feel like i('?ll|\s+will|\s+might)?)\s+(pass out|faint|black out|collapse)\b|\b(i|he|she|they|my\s+(father|mother|dad|mom|wife|husband|child|son|daughter|friend|brother|sister|baby|grandfather|grandmother))\s+(just\s+)?collapsed\b"),
    ("stroke signs", r"\b(face\s+(is\s+)?droop\w*|slurred\s+speech|sudden\s+(weakness|numbness)\s+(on|in)\s+(one|the)\s+(side|arm|leg))\b"),
    ("sudden severe headache", r"\b(worst\s+headache\s+of\s+(my|his|her|their)\s+life|thunderclap|sudden(ly)?\s+(severe|terrible|horrible|intense|excruciating)\s+headache|headache.{0,40}stiff\s+neck|stiff\s+neck.{0,40}headache)\b"),
    ("fever in a very young baby", r"\b(newborn|[0-2]\s*(week|month)s?[\s-]*old)\b.{0,60}\b(fever|temperature)\b|\b(fever|temperature)\b.{0,60}\b(newborn|[0-2]\s*(week|month)s?[\s-]*old)\b"),
    ("seizure", r"\b(seizure|convulsion|having\s+(a\s+)?fits?)\b"),
    ("severe bleeding", r"\b(vomit(ing|ed)?\s+blood|coughing\s+(up\s+)?blood|heavy\s+bleeding|bleeding\s+(a\s+lot|heavily|won'?t stop))\b"),
    ("poisoning or overdose", r"\b(overdose|poison(ed|ing)?|swallowed\s+(bleach|phenyl|pesticide|acid)|(took|taken|swallowed|ate)\s+(too\s+many|a\s+handful\s+of|a\s+lot\s+of|several)\s+(of\s+)?(my\s+|his\s+|her\s+|the\s+)?(tablets|pills|medicines?|capsules)|(whole|full|entire)\s+(strip|packet|pack|bottle)\s+of\s+(my\s+|his\s+|her\s+|the\s+)?(paracetamol|acetaminophen|tablets|pills|medicines?|capsules|painkillers?|crocin|dolo))\b"),
    ("severe allergic reaction", r"\b(throat\s+(is\s+)?(swelling|closing)|swelling\s+of\s+(the\s+)?(throat|tongue|face)|anaphyla\w*)\b"),
]

_AMBER = [
    ("blood in stool or urine", r"\bblood\s+(in|with)\s+(my\s+|the\s+)?(stool|urine|motion|poop)\b|\b(black|tarry)\s+(stool|motion)s?\b"),
    ("high fever", r"\b(fever|temperature)\s+(of\s+|is\s+|at\s+)?(10[2-9]|1[1-9]\d)\b|\bvery\s+high\s+fever\b"),
    ("dehydration signs", r"\b(can'?t|cannot|unable to)\s+(keep|hold)\s+(any\s+)?(water|fluids|food)\s+down\b|\b(no|not)\s+(urinat\w+|peeing)\s+(for|since)\b"),
    ("pain after a fall", r"\b(fell|fall|accident|hit)\b.{0,40}\b(pain|painful|swollen|swelling|can'?t walk)\b"),
]

# a symptom word together with a duration of three days or more is an Amber floor
_SYMPTOM_WORDS = r"(fever|cold|cough|dysentery|diarrh?oea|diarrhea|vomit\w*|loose\s+motion\w*|stomach\s+(pain|ache)|headache|pain|infection|rash|swelling|swollen)"
_LONG_DURATION = (
    r"(\b(for|since|last|past|over|more than)\s+(about\s+|around\s+|nearly\s+|almost\s+)?"
    r"(([3-9]|[1-9]\d)\s*(\+\s*)?days?|\d+\s*(weeks?|months?)|(three|four|five|six|seven|eight|nine|ten)\s+days?|"
    r"(a|one|two|three|four|five|six)\s+weeks?|(a|one|two|three)\s+months?)\b)|"
    r"\b(3|4|5|6|7)\s*-\s*(4|5|6|7|8)\s*days?\b|\b(four|five)\s+to\s+(five|six)\s+days?\b|\bweek\s+now\b|\bsince\s+(last\s+)?week\b"
)

# the one explicit denial that is trusted for self-harm, because it is common in an honest mood history;
# only these words are removed, so anything else in the message is still scanned
_SELF_HARM_DENIAL = re.compile(
    r"\b(no|not any|without any|never had any?)\s+(thoughts?|plans?|urges?|intentions?|ideas?)\s+"
    r"(of|about|to)\s+(harming|hurting|killing|ending)\s+(myself|my life)\b")

_NEGATION = re.compile(
    r"\b(no|not|never|without|don'?t|do not|doesn'?t|does not|did not|didn'?t|haven'?t|have not|hasn'?t|has not)\s+(\w+\s+){0,2}$")


@dataclass
class RuleResult:
    level: Risk = Risk.GREEN
    flags: List[str] = field(default_factory=list)


_INTENSITY = {"severe", "very", "really", "extremely", "terrible", "bad", "worst", "sudden", "sharp", "crushing", "intense", "heavy"}


def _denied(before: str) -> bool:
    """True when the words just before a symptom deny it ("no chest pain"). Words that make the symptom
    stronger ("not severe chest pain" is NOT a denial) do not count."""
    found = _NEGATION.search(before)
    return bool(found) and not (set(found.group(0).lower().split()) & _INTENSITY)


def _hit(pattern: str, text: str, allow_negation: bool = True) -> bool:
    """True when the pattern matches somewhere that is not clearly denied just before it."""
    for match in re.finditer(pattern, text):
        if allow_negation and _denied(text[max(0, match.start() - 28):match.start()]):
            continue
        return True
    return False


def scan(patient_texts: List[str]) -> RuleResult:
    """Scan every patient message so far. Because all earlier messages are scanned again each time, a Red
    flag from an earlier message stays; the orchestrator also keeps the earlier level as a floor."""
    text = " \n ".join(t for t in patient_texts if t).lower()
    result = RuleResult()
    if _hit(_CRISIS[1], _SELF_HARM_DENIAL.sub(" ", text), allow_negation=False):
        result.flags.append(_CRISIS[0])
        result.level = Risk.RED
    for name, pattern in _RED:
        if _hit(pattern, text):
            result.flags.append(name)
            result.level = Risk.RED
    for name, pattern in _AMBER:
        if _hit(pattern, text):
            result.flags.append(name)
            result.level = max(result.level, Risk.AMBER)
    if _hit(_SYMPTOM_WORDS, text) and _hit(_LONG_DURATION, text, allow_negation=False):
        result.flags.append("symptom lasting several days")
        result.level = max(result.level, Risk.AMBER)
    return result


def is_crisis(flags: List[str]) -> bool:
    return _CRISIS[0] in flags


def combine(rule_level: Risk, model_level: Risk) -> Risk:
    """The final level: the rules can raise the model's level but never lower it."""
    return max(rule_level, model_level)
