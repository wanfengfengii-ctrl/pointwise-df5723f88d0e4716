from dataclasses import dataclass

from proof.freeze import get_proof
from review.notes import ReviewNote
from review.submissions import list_filed_notes


@dataclass(frozen=True)
class EditionCandidate:
    note: ReviewNote
    line_text: str


def list_candidates(db, proof):
    frozen = get_proof(db, proof)
    line_text = {line.number: line.text for line in frozen.lines}
    return tuple(EditionCandidate(note, line_text[note.line]) for note in list_filed_notes(db, proof))


def select_filed_notes(db, proof, identifiers):
    requested = tuple(identifiers)
    if any(type(key) is not int for key in requested) or len(set(requested)) != len(requested):
        raise ValueError('须逐条选择不同的校记号')
    selected = set(requested)
    notes = tuple(note for note in list_filed_notes(db, proof) if note.identifier in selected)
    if len(notes) != len(selected):
        raise ValueError('所选校记必须来自基准稿的正式交卷')
    return notes
