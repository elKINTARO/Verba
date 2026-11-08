"""Speech to text, behind one interface.

Nothing outside this package knows who recognises the speech: callers ask
`factory.create_transcriber()` for a `base.Transcriber` and hand it audio. Swapping the
provider is a change in `providers/` and in `factory.py`, and nowhere else —
`tests/test_transcription_adapter.py` holds that line.
"""
