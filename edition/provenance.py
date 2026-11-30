from dataclasses import dataclass


@dataclass(frozen=True)
class EditionCitation:
    edition_line: int
    proof_line: int
    revision: str
    segment: str
    original_position: int
    note_id: int | None


def collect_citations(proof, edition_lines):
    sources = {line.number: line for line in proof.lines}
    citations = []
    for output in edition_lines:
        original = sources[output.proof_line]
        citations.append(EditionCitation(
            output.number, original.number, original.revision, original.segment,
            original.original_position, output.note_id,
        ))
    return tuple(citations)
