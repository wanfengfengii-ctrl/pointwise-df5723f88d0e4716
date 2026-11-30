import json
from dataclasses import asdict, dataclass

from source.credits import Credit
from source.segments import Segment


@dataclass(frozen=True)
class RecordingRevision:
    revision: str
    recording: str
    credit: Credit
    segments: tuple[Segment, ...]


def init_recordings(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS recordings (
            revision TEXT PRIMARY KEY,
            recording TEXT NOT NULL UNIQUE,
            credit_id TEXT NOT NULL,
            credit_name TEXT NOT NULL,
            segments TEXT NOT NULL
        )
    ''')


def insert_revision(db, revision):
    db.execute(
        'INSERT INTO recordings VALUES (?, ?, ?, ?, ?)',
        (
            revision.revision, revision.recording, revision.credit.identifier,
            revision.credit.name, json.dumps([asdict(item) for item in revision.segments], ensure_ascii=False),
        ),
    )


def load_revision(db, revision):
    row = db.execute(
        'SELECT recording, credit_id, credit_name, segments FROM recordings WHERE revision = ?',
        (revision,),
    ).fetchone()
    if row is None:
        return None
    recording, credit_id, credit_name, segments = row
    return RecordingRevision(
        revision, recording, Credit(credit_id, credit_name),
        tuple(Segment(item['identifier'], tuple(item['lines'])) for item in json.loads(segments)),
    )


def find_recording(db, recording):
    row = db.execute('SELECT revision FROM recordings WHERE recording = ?', (recording,)).fetchone()
    return None if row is None else load_revision(db, row[0])
