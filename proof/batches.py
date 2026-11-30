def init_batches(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS batch_members (
            batch TEXT NOT NULL,
            position INTEGER NOT NULL,
            proof TEXT NOT NULL UNIQUE REFERENCES proofs(proof),
            PRIMARY KEY (batch, position)
        )
    ''')


def include_proof(db, batch, proof):
    db.execute('''
        INSERT INTO batch_members (batch, position, proof)
        SELECT ?, COALESCE(MAX(position), 0) + 1, ?
        FROM batch_members WHERE batch = ?
    ''', (batch, proof, batch))


def list_batch_proofs(db, batch):
    return tuple(row[0] for row in db.execute(
        'SELECT proof FROM batch_members WHERE batch = ? ORDER BY position', (batch,),
    ))
