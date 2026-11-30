from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class EditionLine:
    number: int
    proof_line: int
    text: str
    note_id: int | None = None


def apply_notes(proof, notes):
    by_line = defaultdict(list)
    for note in sorted(notes, key=lambda item: item.identifier):
        by_line[note.line].append(note)
    output = []
    for line in proof.lines:
        output.append(EditionLine(len(output) + 1, line.number, line.text))
        for note in by_line[line.number]:
            output.append(EditionLine(len(output) + 1, line.number, f'校记：{note.text}', note.identifier))
    return tuple(output)
