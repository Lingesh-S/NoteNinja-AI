from noteninja.errors import (
    InputError,
    ModelOutputError,
    ModelUnavailableError,
    NoteNinjaError,
    NotesTooLongError,
)


def test_notes_too_long_is_an_input_error() -> None:
    # The CLI exits with code 1 for every InputError, so oversized notes must be one.
    assert issubclass(NotesTooLongError, InputError)


def test_model_errors_are_not_input_errors() -> None:
    # Model failures exit with code 2, so they must not be caught as input errors.
    assert not issubclass(ModelUnavailableError, InputError)
    assert not issubclass(ModelOutputError, InputError)
    assert issubclass(ModelUnavailableError, NoteNinjaError)
