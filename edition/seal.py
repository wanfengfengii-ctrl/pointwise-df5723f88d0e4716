import json
from dataclasses import asdict, dataclass

from edition.apply import EditionLine, apply_notes
from edition.notes import select_filed_notes
from edition.provenance import EditionCitation, collect_citations
from proof.freeze import get_proof
from review.notes import ReviewNote
from storage import Conflict, atomic, identifier


@dataclass(frozen=True)
class SealedEdition:
    number: str
    proof: str
    lines: tuple[EditionLine, ...]
    notes: tuple[ReviewNote, ...]
    citations: tuple[EditionCitation, ...]
    held: 'HeldTrial | None' = None


def init_editions(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS editions (
            number TEXT PRIMARY KEY,
            proof TEXT NOT NULL REFERENCES proofs(proof),
            snapshot TEXT NOT NULL
        )
    ''')


def seal(db, number, proof, identifiers=()):
    identifier(number, '定稿号')
    with atomic(db):
        if db.execute('SELECT 1 FROM editions WHERE number = ?', (number,)).fetchone():
            raise Conflict('定稿号已签出')
        frozen = get_proof(db, proof)
        notes = select_filed_notes(db, proof, identifiers)
        lines = apply_notes(frozen, notes)
        result = SealedEdition(number, proof, lines, notes, collect_citations(frozen, lines))
        db.execute('INSERT INTO editions VALUES (?, ?, ?)', (
            number, proof, json.dumps(asdict(result), ensure_ascii=False),
        ))
        return result
