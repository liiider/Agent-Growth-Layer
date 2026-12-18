class ConflictError(Exception):
    """The requested change conflicts with an existing event or current state."""


class NotFoundError(Exception):
    """A required resource is absent in the requested scope."""
