"""Input cleaning shared by request schemas."""


def trim(value: object) -> object:
    """Trim strings; leave other values for the field's own type check to reject."""
    return value.strip() if isinstance(value, str) else value
