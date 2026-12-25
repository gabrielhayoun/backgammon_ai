"""Shared pytest configuration for the MCP server's tests: the Hypothesis profiles.

``backend/conftest.py`` registers the profiles for the backend's tests; pytest loads it
for nothing under ``sdk/``, so this file registers the same three, with the same sizes,
and ``HYPOTHESIS_PROFILE`` picks one in the same way: ``dev`` (the default, 100
examples), ``ci`` (2,000) and ``nightly`` (100,000). In a run of the whole workspace the
backend's file has loaded its profile already, and loading it again here changes
nothing.
"""

import os
from typing import Final

from hypothesis import settings

DEFAULT_PROFILE: Final = "dev"

settings.register_profile(DEFAULT_PROFILE, max_examples=100)
settings.register_profile("ci", max_examples=2_000, deadline=None, print_blob=True)
settings.register_profile(
    "nightly", max_examples=100_000, deadline=None, print_blob=True
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE") or DEFAULT_PROFILE)
