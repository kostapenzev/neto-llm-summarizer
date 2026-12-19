import pytest

from app.postprocess.cleaner import InvalidLLMOutputError, clean_summary, fallback_summary

KW = dict(max_sentences=3, max_chars=500, min_chars=10)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Hello world, this is fine.  ", "Hello world, this is fine."),
        ("Summary: The cat sat on the mat.", "The cat sat on the mat."),
        ("Вот краткое содержание: Кошка спит дома.", "Кошка спит дома."),
        ("**Bold** text is here.", "Bold text is here."),
        (
            "# Title\n- First point here.\n- Second point here.",
            "Title First point here. Second point here.",
        ),
        ("```\nCode-ish answer here.\n```", "Code-ish answer here."),
        ('"Quoted answer goes here."', "Quoted answer goes here."),
        ("Multiple   spaces\n\nand\nnewlines here.", "Multiple spaces and newlines here."),
    ],
)
def test_clean(raw, expected):
    assert clean_summary(raw, **KW) == expected


def test_limits_sentences():
    assert (
        clean_summary(
            "One is here. Two is here. Three is here.", max_sentences=2, max_chars=500, min_chars=1
        )
        == "One is here. Two is here."
    )


def test_truncates_long_output():
    out = clean_summary("word " * 200, max_sentences=3, max_chars=50, min_chars=1)
    assert len(out) <= 50 and out.endswith("…")


@pytest.mark.parametrize("raw", ["", "   ", None, 42, "ok"])
def test_invalid_output_raises(raw):
    with pytest.raises(InvalidLLMOutputError):
        clean_summary(raw, **KW)


def test_fallback_takes_first_sentences():
    src = "First one. Second one! Third one? Fourth."
    assert fallback_summary(src, max_sentences=2, max_chars=100) == "First one. Second one!"
