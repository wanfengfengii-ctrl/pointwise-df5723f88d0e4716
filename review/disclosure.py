import json
from dataclasses import asdict, dataclass

from review.assignments import get_assignment, list_open_reviews
from review.receipts import Association, IssuedFragment, append_issued, list_issued_associations, read_issued
from storage import Conflict, Missing, atomic, identifier


@dataclass(frozen=True)
class DisclosureCandidate:
    key: str
    text: str
    association: Association


@dataclass(frozen=True)
class DisclosureResult:
    number: str
    reader: str
    proof: str
    mode: str
    lines: tuple[int, ...]
    issued: tuple[IssuedFragment, ...]
    pending: int


def init_disclosures(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS disclosures (
            number TEXT PRIMARY KEY,
            reader TEXT NOT NULL,
            proof TEXT NOT NULL,
            mode TEXT NOT NULL,
            lines TEXT NOT NULL,
            plan TEXT NOT NULL,
            FOREIGN KEY (reader, proof) REFERENCES assignments(reader, proof)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS disclosures_reader ON disclosures(reader)')


def _find(db, number):
    return db.execute('SELECT reader, proof, mode, lines, plan FROM disclosures WHERE number = ?', (number,)).fetchone()


def _result(db, number, row):
    reader, proof, mode, lines, plan = row
    issued = read_issued(db, number)
    return DisclosureResult(number, reader, proof, mode, tuple(json.loads(lines)), issued, len(json.loads(plan)) - len(issued))


def get_disclosure(db, reader, number):
    row = _find(db, number)
    if row is None or row[0] != reader:
        raise Missing('找不到此校读员的揭名号')
    return _result(db, number, row)


def _validate_plan(proof, mode, lines, candidates):
    if mode not in ('source', 'credit', 'both') or not lines or not candidates:
        raise ValueError('出处请求缺少有效片段')
    keys = set()
    for candidate in candidates:
        edge = candidate.association
        if candidate.key in keys:
            raise ValueError('出处片段标识重复')
        keys.add(candidate.key)
        if edge.kind == 'source' and mode != 'credit' and edge.subject == proof and edge.line in lines:
            continue
        if edge.kind == 'credit' and mode != 'source' and edge.line is None:
            continue
        raise ValueError('出处片段与请求不符')


def _issue_available(db, number, proof, reader, plan, issued):
    open_proofs = set(list_open_reviews(db, reader))
    history = list_issued_associations(db, reader)
    open_recordings = {edge.target for edge in history if edge.kind == 'source' and edge.subject in open_proofs}
    credited_recordings = {edge.subject for edge in history if edge.kind == 'credit'}
    used = {fragment.key for fragment in issued}
    position = len(issued)

    for item in plan:
        if item['key'] in used:
            continue
        edge = Association(**item['association'])
        # An attribution path joins one proof line and one credit at the same recording.
        if edge.kind == 'source':
            if edge.subject in open_proofs and edge.target in credited_recordings:
                continue
            if edge.subject in open_proofs:
                open_recordings.add(edge.target)
        else:
            if proof in open_proofs or edge.subject in open_recordings:
                continue
            credited_recordings.add(edge.subject)
        position += 1
        append_issued(db, number, IssuedFragment(position, item['key'], item['text'], edge))


def process_disclosure(db, reader, number, proof, mode, lines, candidates):
    identifier(number, '揭名号')
    lines = tuple(lines)
    with atomic(db):
        row = _find(db, number)
        if row is not None:
            if (row[0], row[1], row[2], tuple(json.loads(row[3]))) != (reader, proof, mode, lines):
                raise Conflict('揭名号已绑定不同参数')
        else:
            if get_assignment(db, reader, proof) is None:
                raise PermissionError('请先领原校样')
            candidates = tuple(candidates)
            _validate_plan(proof, mode, lines, candidates)
            ordered = sorted(candidates, key=lambda item: item.association.kind != 'source')
            plan = json.dumps([asdict(item) for item in ordered], ensure_ascii=False)
            row = (reader, proof, mode, json.dumps(lines), plan)
            db.execute('INSERT INTO disclosures VALUES (?, ?, ?, ?, ?, ?)', (number, *row))

        result = _result(db, number, row)
        if result.pending:
            _issue_available(db, number, proof, reader, json.loads(row[4]), result.issued)
            result = _result(db, number, row)
        return result
