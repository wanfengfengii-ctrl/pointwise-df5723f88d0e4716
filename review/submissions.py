from dataclasses import dataclass

from review.assignments import mark_submitted, require_bound
from review.notes import ReviewNote, list_draft_notes
from storage import atomic


@dataclass(frozen=True)
class Submission:
    reader: str
    proof: str
    notes: tuple[ReviewNote, ...]


def init_submissions(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS submissions (
            token TEXT PRIMARY KEY REFERENCES assignments(token)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS filed_notes (
            id INTEGER PRIMARY KEY REFERENCES review_notes(id),
            token TEXT NOT NULL REFERENCES submissions(token),
            line INTEGER NOT NULL,
            text TEXT NOT NULL
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS filed_notes_token ON filed_notes(token, line, id)')


def get_submission(db, reader, proof):
    row = db.execute('''
        SELECT s.token FROM submissions AS s
        JOIN assignments AS a ON a.token = s.token
        WHERE a.reader = ? AND a.proof = ?
    ''', (reader, proof)).fetchone()
    if row is None:
        return None
    notes = db.execute('SELECT id, line, text FROM filed_notes WHERE token = ? ORDER BY line, id', row)
    return Submission(reader, proof, tuple(ReviewNote(key, proof, reader, line, text) for key, line, text in notes))


def submit_review(db, reader, proof, token):
    with atomic(db):
        assignment = require_bound(db, reader, proof, token)
        if assignment.submitted:
            return get_submission(db, reader, proof)
        notes = list_draft_notes(db, assignment)
        db.execute('INSERT INTO submissions (token) VALUES (?)', (token,))
        db.executemany('INSERT INTO filed_notes VALUES (?, ?, ?, ?)', (
            (note.identifier, token, note.line, note.text) for note in notes
        ))
        mark_submitted(db, assignment)
        return Submission(reader, proof, notes)


def list_filed_notes(db, proof):
    return tuple(ReviewNote(*row) for row in db.execute('''
        SELECT n.id, a.proof, a.reader, n.line, n.text
        FROM filed_notes AS n JOIN assignments AS a ON a.token = n.token
        WHERE a.proof = ? ORDER BY n.line, n.id
    ''', (proof,)))
