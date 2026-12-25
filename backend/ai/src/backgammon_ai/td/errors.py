"""The TD network's exceptions: a branch of the AI package's hierarchy.

Every error here is a :class:`NetworkError`, itself an
:class:`~backgammon_ai.errors.AiError`, so a caller can catch the network's errors
alone, or the whole package's:

- :class:`InvalidNetworkError`: a value built from data that breaks its rules, such
  as arrays that make no 196-H-5 network, chances that contradict each other, a
  provenance that cannot be written, or counts the encoding cannot hold. Like the
  package's other invalid values, it is also a :class:`ValueError`.
- :class:`ModelFileError` and its four kinds: a model's files that cannot be loaded.
  The format's version is unknown (:class:`ModelVersionError`), the arrays have the
  wrong shapes (:class:`ModelShapeError`), the weights are not those the manifest
  names (:class:`ModelChecksumError`), or anything else breaks the format
  (:class:`ModelFormatError`): a missing file, a manifest that is not JSON, a field
  missing, extra or of the wrong type, an unknown encoding or dtype, an archive that
  does not hold the four arrays.
"""

from backgammon_ai.errors import AiError

__all__ = [
    "InvalidNetworkError",
    "ModelChecksumError",
    "ModelFileError",
    "ModelFormatError",
    "ModelShapeError",
    "ModelVersionError",
    "NetworkError",
]


class NetworkError(AiError):
    """Base class of the TD network's errors."""


class InvalidNetworkError(NetworkError, ValueError):
    """A network, its outputs, its provenance or a position breaks its rules.

    The message names the value and says what it must be.
    """


class ModelFileError(NetworkError):
    """A model's files cannot be loaded: base class of the four kinds of refusal.

    The message names the file and says what is wrong with it.
    """


class ModelFormatError(ModelFileError):
    """A model's files do not follow the format.

    A file is missing or unreadable; the manifest is not a JSON object, is not a TD
    network's, lacks a field, has an extra one or one of the wrong type; it names an
    encoding or a dtype this code does not know; or the weights file is not an
    archive of the four arrays, in the manifest's dtype, of finite numbers.
    """


class ModelVersionError(ModelFileError):
    """The manifest's format version is not one this code reads."""


class ModelShapeError(ModelFileError):
    """The arrays' shapes make no 196-H-5 network, or differ from the manifest's."""


class ModelChecksumError(ModelFileError):
    """The weights file's SHA-256 is not the one the manifest names.

    The file changed after the manifest was written, or the manifest belongs to
    other weights.
    """
