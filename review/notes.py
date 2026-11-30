from dataclasses import dataclass

from review.assignments import require_bound
from storage import Conflict, atomic


@dataclass(frozen=True)
class ReviewNote:
    identifier: int
    proof: str
    reader: str
    line: int
    text: str


def init_review_notes(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS review_notes (
            id INTEGER PRIMARY KEY,
            token TEXT NOT NULL REFERENCES assignments(token),
            line INTEGER NOT NULL,
            text TEXT NOT NULL
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS review_notes_token ON review_notes(token, line, id)')


def save_note(db, reader, proof, token, line, text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('校记不能为空')
    if type(line) is not int:
        raise ValueError('校样行须为整数')
    text = text.strip()
    with atomic(db):
        assignment = require_bound(db, reader, proof, token)
        if assignment.submitted:
            raise Conflict('此稿已交，校记不可再填')
        known = db.execute(
            'SELECT 1 FROM proof_lines WHERE proof = ? AND number = ?', (proof, line),
        ).fetchone()
        if not known:
            raise ValueError('找不到这条校样行')
        cursor = db.execute(
            'INSERT INTO review_notes (token, line, text) VALUES (?, ?, ?)', (token, line, text),
        )
        return ReviewNote(cursor.lastrowid, proof, reader, line, text)


def list_draft_notes(db, assignment):
    return tuple(ReviewNote(note_id, assignment.proof, assignment.reader, line, text)
                 for note_id, line, text in db.execute('''
        SELECT id, line, text FROM review_notes WHERE token = ? ORDER BY line, id
    ''', (assignment.token,)))
