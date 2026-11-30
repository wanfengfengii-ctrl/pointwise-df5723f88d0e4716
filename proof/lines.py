from dataclasses import dataclass

from proof.ranges import OriginalLine


@dataclass(frozen=True)
class ProofLine:
    number: int
    revision: str
    segment: str
    original_position: int
    text: str


def number_lines(rows: list[OriginalLine]):
    return tuple(
        ProofLine(number, row.revision, row.segment, row.position, row.text)
        for number, row in enumerate(rows, 1)
    )
