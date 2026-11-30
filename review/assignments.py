from dataclasses import dataclass
from secrets import token_urlsafe

from proof.freeze import get_proof
from storage import atomic, identifier


@dataclass(frozen=True)
class ReviewAssignment:
    reader: str
    proof: str
    token: str
    submitted: bool


def init_assignments(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS assignments (
            reader TEXT NOT NULL,
            proof TEXT NOT NULL REFERENCES proofs(proof),
            token TEXT PRIMARY KEY,
            submitted INTEGER NOT NULL DEFAULT 0 CHECK (submitted IN (0, 1)),
            UNIQUE (reader, proof)
        )
    ''')


def get_assignment(db, reader, proof):
    row = db.execute(
        'SELECT token, submitted FROM assignments WHERE reader = ? AND proof = ?',
        (reader, proof),
    ).fetchone()
    return None if row is None else ReviewAssignment(reader, proof, row[0], bool(row[1]))


def claim_review(db, reader, proof):
    identifier(reader, '校读员')
    with atomic(db):
        get_proof(db, proof)
        existing = get_assignment(db, reader, proof)
        if existing is not None:
            return existing
        token = token_urlsafe(24)
        db.execute('INSERT INTO assignments (reader, proof, token) VALUES (?, ?, ?)', (reader, proof, token))
        return ReviewAssignment(reader, proof, token, False)


def require_bound(db, reader, proof, token):
    assignment = get_assignment(db, reader, proof)
    if assignment is None or assignment.token != token:
        raise PermissionError('原页与校读员或稿号不符')
    return assignment


def list_open_reviews(db, reader):
    return tuple(row[0] for row in db.execute('''
        SELECT proof FROM assignments WHERE reader = ? AND submitted = 0 ORDER BY proof
    ''', (reader,)))


def mark_submitted(db, assignment):
    db.execute('UPDATE assignments SET submitted = 1 WHERE token = ?', (assignment.token,))
