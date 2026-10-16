"""Safe errors at the durable conversation boundary."""


class PersistenceError(RuntimeError):
    """Safe client-facing failure without SQL, content, or connection details."""


class DurationError(PersistenceError):
    """The bound timing session is missing or no longer active."""


class SessionNotFound(PersistenceError):
    """The requested conversation does not exist."""
