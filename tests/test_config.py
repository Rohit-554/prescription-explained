from datetime import time

import pytest

from prescription_explained.config import ConfigError, load_settings


def test_defaults_need_no_keys():
    s = load_settings({})
    assert s.google_api_key is None
    assert s.confidence_threshold == 0.8
    assert s.morning == time(8, 0) and s.night == time(21, 0)
    assert not s.tracing_enabled


def test_tracing_needs_both_langfuse_keys():
    assert not load_settings({"LANGFUSE_PUBLIC_KEY": "pk"}).tracing_enabled
    assert load_settings({"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"}).tracing_enabled


@pytest.mark.parametrize(
    "env",
    [{"CONFIDENCE_THRESHOLD": "high"}, {"CONFIDENCE_THRESHOLD": "1.5"}, {"MORNING_TIME": "8am"}],
)
def test_bad_values_are_rejected(env):
    with pytest.raises(ConfigError):
        load_settings(env)
