import pytest

from app.postprocess.cleaner import InvalidLLMOutputError, clean_summary, fallback_summary

KW = dict(max_sentences=3, max_chars=500, min_chars=10)


# Табличные примеры проверяют очистку формата и лишнего текста ответа модели.
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Привет, мир, всё в порядке.  ", "Привет, мир, всё в порядке."),
        ("Краткое содержание: Кошка спит дома.", "Кошка спит дома."),
        ("Вот краткое содержание: Кошка спит дома.", "Кошка спит дома."),
        # англоязычная преамбула тоже убирается: модель может ответить на любом языке
        ("Summary: The cat sat on the mat.", "The cat sat on the mat."),
        ("**Жирный** текст здесь.", "Жирный текст здесь."),
        (
            "# Заголовок\n- Первый пункт здесь.\n- Второй пункт здесь.",
            "Заголовок Первый пункт здесь. Второй пункт здесь.",
        ),
        ("```\nОтвет в блоке кода.\n```", "Ответ в блоке кода."),
        ('"Ответ в кавычках здесь."', "Ответ в кавычках здесь."),
        ("Несколько   пробелов\n\nи\nпереносов строк.", "Несколько пробелов и переносов строк."),
    ],
)
def test_clean(raw, expected):
    assert clean_summary(raw, **KW) == expected


def test_limits_sentences():
    out = clean_summary(
        "Первое предложение. Второе предложение. Третье предложение.",
        max_sentences=2,
        max_chars=500,
        min_chars=1,
    )
    assert out == "Первое предложение. Второе предложение."


def test_truncates_long_output():
    out = clean_summary("слово " * 200, max_sentences=3, max_chars=50, min_chars=1)
    assert len(out) <= 50 and out.endswith("…")


@pytest.mark.parametrize("raw", ["", "   ", None, 42, "ок"])
def test_invalid_output_raises(raw):
    with pytest.raises(InvalidLLMOutputError):
        clean_summary(raw, **KW)


def test_fallback_takes_first_sentences():
    src = "Первое. Второе! Третье? Четвёртое."
    assert fallback_summary(src, max_sentences=2, max_chars=100) == "Первое. Второе!"


def test_unescapes_entities_from_model_answer():
    assert clean_summary("Условие a &lt; b и c &amp; d выполняется.", **KW) == (
        "Условие a < b и c & d выполняется."
    )
