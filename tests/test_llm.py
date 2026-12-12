from prescription_explained.config import load_settings
from prescription_explained.llm import text_model, tracing_callbacks
from prescription_explained.models import Explanation


def test_tracing_is_off_without_keys():
    assert tracing_callbacks(load_settings({})) == []


def test_text_model_needs_a_key():
    import pytest

    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY or GROQ_API_KEY"):
        text_model(load_settings({}), Explanation)


def test_gemini_with_groq_backup():
    s = load_settings({"GOOGLE_API_KEY": "g", "GROQ_API_KEY": "q"})
    model = text_model(s, Explanation)
    assert len(model.fallbacks) == 1
