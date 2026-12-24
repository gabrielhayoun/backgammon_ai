"""Shared pytest configuration for all backend tests: the Hypothesis profiles.

pytest loads this file for any test under ``backend/``, so each package's properties
run at the same size, including when one package's tests are run on their own.

The ``HYPOTHESIS_PROFILE`` environment variable picks how hard the properties are
pushed, with no code change:

- ``dev`` (the default): a quick run for local work and the git hooks;
- ``ci``: 2,000 examples per property, used by the CI backend job;
- ``nightly``: 100,000 examples per property, for the scheduled run.

CI and nightly runs have no deadline, because shared runners have unpredictable
timings, and print a reproduction blob for any failure, so it can be replayed
locally with ``@reproduce_failure``. An unset or empty variable means ``dev``; an
unknown profile name fails the run.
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
