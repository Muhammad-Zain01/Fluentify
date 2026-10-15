"""Failures returned by HTTP speech workflows, independent of HTTP status codes."""


class SpeechError(RuntimeError):
    pass


class SpeechUnavailable(SpeechError):
    pass


class SpeechTimeout(SpeechError):
    pass


class InvalidRecording(SpeechError):
    pass


class InvalidSpeechOutput(SpeechError):
    pass
