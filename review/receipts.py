import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Association:
    kind: str
    subject: str
    target: str
    line: int | None = None


@dataclass(frozen=True)
class IssuedFragment:
    position: int
    key: str
    text: str
    association: Association


def init_receipts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS issued_fragments (
            number TEXT NOT NULL REFERENCES disclosures(number),
            position INTEGER NOT NULL,
            piece_key TEXT NOT NULL,
            text TEXT NOT NULL,
            association TEXT NOT NULL,
            PRIMARY KEY (number, position),
            UNIQUE (number, piece_key)
        )
    ''')


def append_issued(db, number, fragment):
    db.execute('INSERT INTO issued_fragments VALUES (?, ?, ?, ?, ?)', (
        number, fragment.position, fragment.key, fragment.text,
        json.dumps(asdict(fragment.association), ensure_ascii=False),
    ))


def read_issued(db, number):
    return tuple(
        IssuedFragment(position, key, text, Association(**json.loads(association)))
        for position, key, text, association in db.execute('''
            SELECT position, piece_key, text, association FROM issued_fragments
            WHERE number = ? ORDER BY position
        ''', (number,))
    )


def list_issued_associations(db, reader):
    return tuple(Association(**json.loads(row[0])) for row in db.execute('''
        SELECT f.association FROM issued_fragments AS f
        JOIN disclosures AS d ON d.number = f.number WHERE d.reader = ?
        ORDER BY d.number, f.position
    ''', (reader,)))
