"""Size groups of pull requests.

See features/dashboard/pull-request-size.feature. Size is additions plus
deletions. It is shown in the waiting list and given to the language model
when it chooses or discusses a reviewer.
"""

from enum import StrEnum

# Common review advice is to keep a pull request under 200-400 changed lines.
MEDIUM_FROM_LINES = 100
LARGE_FROM_LINES = 400


class SizeGroup(StrEnum):
    SMALL = "Small"
    MEDIUM = "Medium"
    LARGE = "Large"


def size_group(lines: int) -> SizeGroup:
    if lines >= LARGE_FROM_LINES:
        return SizeGroup.LARGE
    if lines >= MEDIUM_FROM_LINES:
        return SizeGroup.MEDIUM
    return SizeGroup.SMALL


def size_text(lines: int) -> str:
    large = size_group(lines) == SizeGroup.LARGE
    return f"{lines} lines · Large" if large else f"{lines} lines"
