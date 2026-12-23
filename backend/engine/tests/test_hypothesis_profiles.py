"""The Hypothesis profiles: a quick local default, plus CI and nightly sizes."""

import os

import pytest
from hypothesis import settings


@pytest.mark.parametrize(("profile", "examples"), [("ci", 2_000), ("nightly", 100_000)])
def test_ci_and_nightly_profiles_run_the_promised_number_of_examples(
    profile: str, examples: int
) -> None:
    assert settings.get_profile(profile).max_examples == examples


def test_the_local_default_is_quicker_than_ci() -> None:
    quick = settings.get_profile("dev").max_examples

    assert quick < settings.get_profile("ci").max_examples


def test_the_environment_variable_selects_the_active_profile() -> None:
    expected = settings.get_profile(os.environ.get("HYPOTHESIS_PROFILE") or "dev")

    active = settings()  # a settings object built from the loaded profile

    assert active.max_examples == expected.max_examples
    assert active.deadline == expected.deadline
