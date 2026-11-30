import json

from edition.apply import EditionLine
from edition.provenance import EditionCitation
from edition.seal import SealedEdition
from review.notes import ReviewNote
from storage import Missing


def get_history(db, number):
    row = db.execute('SELECT snapshot FROM editions WHERE number = ?', (number,)).fetchone()
    if row is None:
        raise Missing(f'找不到定稿：{number}')
    saved = json.loads(row[0])
    return SealedEdition(
        saved['number'], saved['proof'],
        tuple(EditionLine(**item) for item in saved['lines']),
        tuple(ReviewNote(**item) for item in saved['notes']),
        tuple(EditionCitation(**item) for item in saved['citations']),
    )
