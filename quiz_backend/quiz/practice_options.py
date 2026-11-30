"""Validated per-session preferences. These never override runner or provider policy."""

from dataclasses import dataclass, fields


@dataclass(frozen=True)
class PracticeOptions:
    rank_blanks: bool = False
    identifiers: bool = True
    intensity: str = "balanced"
    min_blanks: int = 1
    max_blanks: int = 6
    pool_size: int = 3
    retry_limit: int = 2

    @classmethod
    def read(cls, data=None):
        if data is None:
            return cls()
        if not isinstance(data, dict) or set(data) - {f.name for f in fields(cls)}:
            raise ValueError("Invalid coding practice options.")
        result = cls(**data)
        if (
            type(result.rank_blanks) is not bool
            or type(result.identifiers) is not bool
            or result.intensity not in ("light", "balanced", "substantial")
        ):
            raise ValueError("Invalid variation or blank selection preference.")
        for value, low, high in [
            (result.min_blanks, 1, 12),
            (result.max_blanks, 1, 12),
            (result.pool_size, 1, 12),
            (result.retry_limit, 0, 5),
        ]:
            if type(value) is not int or not low <= value <= high:
                raise ValueError("Coding practice setting is outside the supported range.")
        if result.min_blanks > result.max_blanks:
            raise ValueError("Minimum blanks cannot exceed maximum blanks.")
        return result
