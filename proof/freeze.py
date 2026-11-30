from dataclasses import dataclass

from proof.batches import include_proof
from proof.compose import compose_proof
from proof.lines import ProofLine
from storage import Conflict, Missing, atomic, identifier


@dataclass(frozen=True)
class FrozenProof:
    proof: str
    batch: str
    lines: tuple[ProofLine, ...]


def init_proofs(db):
    db.execute('CREATE TABLE IF NOT EXISTS proofs (proof TEXT PRIMARY KEY)')
    db.execute('''
        CREATE TABLE IF NOT EXISTS proof_lines (
            proof TEXT NOT NULL REFERENCES proofs(proof),
            number INTEGER NOT NULL,
            revision TEXT NOT NULL REFERENCES recordings(revision),
            segment TEXT NOT NULL,
            original_position INTEGER NOT NULL,
            text TEXT NOT NULL,
            PRIMARY KEY (proof, number)
        )
    ''')


def freeze(db, proof, batch, excerpts):
    identifier(proof, '稿号')
    identifier(batch, '批次')
    with atomic(db):
        existing = db.execute('SELECT 1 FROM proofs WHERE proof = ?', (proof,)).fetchone()
        if existing:
            raise Conflict(f'稿号已冻结：{proof}')
        lines = compose_proof(db, excerpts)
        db.execute('INSERT INTO proofs (proof) VALUES (?)', (proof,))
        db.executemany('INSERT INTO proof_lines VALUES (?, ?, ?, ?, ?, ?)', (
            (proof, line.number, line.revision, line.segment, line.original_position, line.text)
            for line in lines
        ))
        include_proof(db, batch, proof)
    return FrozenProof(proof, batch, lines)


def get_proof(db, proof):
    row = db.execute('SELECT batch FROM batch_members WHERE proof = ?', (proof,)).fetchone()
    if row is None:
        raise Missing(f'此校样不可领：{proof}')
    lines = db.execute('''
        SELECT number, revision, segment, original_position, text
        FROM proof_lines WHERE proof = ? ORDER BY number
    ''', (proof,))
    return FrozenProof(proof, row[0], tuple(ProofLine(*line) for line in lines))
