"""Sentence-level media bias types: the ones a single article can show on its own.
(Omission, story choice and placement need other outlets' coverage, so they are left out.)"""

BIAS_TYPES = {
    "loaded_wording": ("Loaded wording", "emotionally charged or judgmental words where neutral ones would do (slammed, radical, scheme)"),
    "sensationalism": ("Sensationalism", "exaggeration or drama beyond what the facts support (chaos, bombshell, catastrophe)"),
    "opinion_as_fact": ("Opinion as fact", "a judgment or interpretation stated by the writer as if it were established fact"),
    "unsupported_claim": ("Unsupported claim", "a factual assertion with no source, evidence or attribution"),
    "name_calling": ("Name-calling", "labels or slurs that disparage a person or group instead of describing them"),
    "identity_detail": ("Identity detail", "a person's race, gender, religion, nationality, age or similar trait mentioned when the story does not need it (black teenager kills, female officer fails)"),
    "mind_reading": ("Mind reading", "asserting what someone secretly thinks, wants or intends, without evidence"),
}


def describe() -> str:
    return "\n".join(f"- {key}: {label}: {definition}" for key, (label, definition) in BIAS_TYPES.items())
