"""Valid cumulative active practice time."""


class InvalidDuration(ValueError):
    pass


def validate_duration(value: object) -> int:
    if type(value) is not int or not 0 <= value <= 2_147_483_647:
        raise InvalidDuration("duration_seconds must be an integer between 0 and 2147483647.")
    return value
