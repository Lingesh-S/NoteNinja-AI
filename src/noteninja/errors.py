"""Errors NoteNinja raises. The command line maps them to exit codes."""


class NoteNinjaError(Exception):
    """Base class for every NoteNinja error."""


class InputError(NoteNinjaError):
    """A lecture or notes file can't be used: missing, unsupported, empty or unreadable."""


class NotesTooLongError(InputError):
    """The notes don't fit in the model's context budget."""


class ModelUnavailableError(NoteNinjaError):
    """The model runtime can't be reached, or the model isn't available."""


class AudioUnavailableError(NoteNinjaError):
    """Recordings can't be transcribed: the audio extra, speech model or GPU isn't available."""


class ModelOutputError(NoteNinjaError):
    """The model's reply didn't match the expected schema, even after a retry."""
