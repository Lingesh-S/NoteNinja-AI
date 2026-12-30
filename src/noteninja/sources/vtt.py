"""Writing a transcript as WebVTT captions."""

import html

from noteninja.domain import Transcript


def render_vtt(transcript: Transcript) -> str:
    """The transcript as a caption file that players and NoteNinja can read."""
    cues = [
        # A cue has to last some time, and a single word can be reported as taking none.
        f"{_timestamp(s.start)} --> {_timestamp(max(s.end, s.start + 0.001))}\n"
        f"{html.escape(s.text, quote=False)}\n"
        for s in transcript.segments
    ]
    return "\n".join(["WEBVTT\n", *cues])


def _timestamp(seconds: float) -> str:
    millis = round(seconds * 1000)
    minutes, millis = divmod(millis, 60_000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{millis // 1000:02d}.{millis % 1000:03d}"
