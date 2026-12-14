from factsfirst import direction

FLAT = {"coef": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "intercept": [0, 0, 0]}  # leaves the raw probabilities as they are
LONG = "This paragraph has more than twelve words in it so that the reader does not skip it at all."


def test_reads_each_paragraph_and_averages():
    seen = []

    def classify(chunks):
        seen.extend(chunks)
        return [[0.8, 0.1, 0.1], [0.2, 0.1, 0.7]][: len(chunks)]

    got = direction.read(f"By A Reporter\n{LONG}\n{LONG} Fox News said so.", classify, FLAT)
    assert len(seen) == 2 and "[outlet]" in seen[1]  # the byline is skipped, the outlet name hidden
    assert got == {"local": -0.2, "local_label": "left"}  # mean 0.5 left, 0.4 right, on the -2 to 2 scale


def test_calibration_can_move_the_label_and_short_text_has_no_reading():
    lean_left = lambda chunks: [[0.6, 0.3, 0.1]] * len(chunks)  # noqa: E731
    assert direction.read(LONG, lean_left, FLAT)["local_label"] == "left"
    assert direction.read(LONG, lean_left, {**FLAT, "intercept": [-3, 0, 0]})["local_label"] == "centre"
    assert direction.read("Too short.", lean_left, FLAT) == {"local": None, "local_label": None}
