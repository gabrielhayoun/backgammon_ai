"""The TD network's package: its public names, its values, its errors, its imports.

numpy is imported by ``backgammon_ai.td`` only, so the package root, the search, the
evaluators and the arena stay cheap to import for the bots that do not use the
network (spec Q001, PY614). A fresh interpreter checks it, since this test process
has imported numpy long before.
"""

import dataclasses
import subprocess
import sys
from importlib import import_module
from typing import Final

import pytest
from ai_test_td import SEEDED_GATING, SEEDED_PROVENANCE, seeded_network

import backgammon_ai
import backgammon_ai.evaluators
from backgammon_ai import td
from backgammon_ai.errors import AiError
from backgammon_ai.td import (
    InvalidNetworkError,
    Model,
    ModelChecksumError,
    ModelFileError,
    ModelFormatError,
    ModelShapeError,
    ModelVersionError,
    NetworkError,
    Probabilities,
)

MODULES: Final = [
    "bots",
    "champion",
    "encoding",
    "encodings",
    "errors",
    "evaluator",
    "expert",
    "model",
    "network",
    "outputs",
]

VALUE_OBJECTS: Final = [
    pytest.param(seeded_network(hidden_units=2), id="TDNetwork"),
    pytest.param(Probabilities(0.5, 0.0, 0.0, 0.0, 0.0), id="Probabilities"),
    pytest.param(SEEDED_PROVENANCE, id="Provenance"),
    pytest.param(SEEDED_GATING, id="GatingSummary"),
    pytest.param(Model(seeded_network(hidden_units=2), SEEDED_PROVENANCE), id="Model"),
]

FILE_ERRORS: Final = [
    ModelFormatError,
    ModelVersionError,
    ModelShapeError,
    ModelChecksumError,
]


def test_the_package_exports_exactly_the_public_names_of_its_modules() -> None:
    public = {
        name
        for module in MODULES
        for name in import_module(f"backgammon_ai.td.{module}").__all__
    }

    assert set(td.__all__) == public
    for name in td.__all__:
        assert hasattr(td, name), name


@pytest.mark.parametrize(
    "package",
    [backgammon_ai, backgammon_ai.evaluators],
    ids=["the root", "the evaluators"],
)
def test_the_network_is_left_to_its_own_package(package: object) -> None:
    exported = getattr(package, "__all__", [])

    assert not set(td.__all__) & set(exported)


@pytest.mark.parametrize("value", VALUE_OBJECTS)
def test_value_objects_cannot_be_changed_in_place(value: object) -> None:
    assert dataclasses.is_dataclass(value)
    first_field = dataclasses.fields(value)[0].name

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, first_field, None)


@pytest.mark.parametrize("value", VALUE_OBJECTS)
def test_value_objects_use_slots_instead_of_an_instance_dict(value: object) -> None:
    assert not hasattr(value, "__dict__")


# --------------------------------------------------------------- the errors


def test_the_networks_errors_are_a_branch_of_the_ai_packages() -> None:
    assert issubclass(NetworkError, AiError)
    assert issubclass(InvalidNetworkError, NetworkError)
    assert issubclass(ModelFileError, NetworkError)


def test_an_invalid_value_is_a_value_error_and_a_file_error_is_not() -> None:
    assert issubclass(InvalidNetworkError, ValueError)
    assert not issubclass(ModelFileError, ValueError)


@pytest.mark.parametrize("error", FILE_ERRORS)
def test_each_refusal_of_a_model_has_its_own_error(error: type[Exception]) -> None:
    assert issubclass(error, ModelFileError)
    assert set(error.__mro__) & set(FILE_ERRORS) == {error}


# -------------------------------------------------------------- the imports


def imports_numpy(*modules: str) -> bool:
    """Tell whether importing ``modules`` in a fresh interpreter imports numpy."""
    code = "\n".join(
        [
            *(f"import {module}" for module in modules),
            "import sys",
            "print('numpy' in sys.modules)",
        ]
    )
    finished = subprocess.run(  # noqa: S603 - this interpreter, code of this test
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return finished.stdout.strip() == "True"


def test_the_bots_that_do_not_use_the_network_never_import_numpy() -> None:
    assert not imports_numpy(
        "backgammon_ai",
        "backgammon_ai.search",
        "backgammon_ai.evaluators",
        "backgammon_ai.arena",
        "backgammon_ai.arena.registry",
    )


def test_the_network_imports_numpy() -> None:
    assert imports_numpy("backgammon_ai.td")
