from app import guard


def test_clean_reply_is_untouched():
    text = "Rest your neck and use a warm compress. See a doctor if it gets worse."
    assert guard.clean(text) == (text, 0)


def test_dose_sentence_is_removed():
    out, n = guard.clean("Rest well. Take paracetamol 500 mg every six hours. Drink water.")
    assert n == 1 and "500" not in out and "Rest well." in out and "Drink water." in out


def test_prescription_drug_sentence_is_removed():
    out, n = guard.clean("You may need amoxicillin for this. Drink fluids.")
    assert n == 1 and "amoxicillin" not in out.lower() and "cannot suggest medicines" in out


def test_all_sentences_removed_still_gives_a_safe_reply():
    out, n = guard.clean("Take 2 tablets daily.")
    assert n == 1 and out.startswith("I cannot suggest")
