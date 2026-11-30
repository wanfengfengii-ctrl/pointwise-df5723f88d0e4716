import json
from dataclasses import asdict, dataclass

from edition.apply import EditionLine
from edition.provenance import EditionCitation
from edition.seal import SealedEdition
from proof.freeze import get_proof
from review.submissions import list_filed_notes
from storage import Conflict, Missing, atomic, identifier


@dataclass(frozen=True)
class EditOutcome:
    note_id: int
    status: str
    reason: str
    selected: str
    replacement: str
    reader: str
    note_text: str


@dataclass(frozen=True)
class HeldTrial:
    line: int
    text: str
    outcomes: tuple[EditOutcome, ...]


@dataclass(frozen=True)
class TrialState:
    proof: str
    line: int
    version: int
    base: str
    text: str
    outcomes: tuple[EditOutcome, ...]


def init_trials(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS trials (
            proof TEXT NOT NULL,
            line INTEGER NOT NULL,
            version INTEGER NOT NULL,
            edits TEXT NOT NULL,
            PRIMARY KEY (proof, line)
        )
    ''')

def _base_text(db, proof, line):
    frozen = get_proof(db, proof)
    for item in frozen.lines:
        if item.number == line:
            return item.text
    raise Missing(f'找不到校样行：{proof} 第 {line} 行')


def _read(db, proof, line):
    row = db.execute(
        'SELECT version, edits FROM trials WHERE proof = ? AND line = ?', (proof, line),
    ).fetchone()
    if row is None:
        return 0, []
    return row[0], json.loads(row[1])


def _check_version(stored, given):
    if type(given) is int:
        wanted = given
    else:
        if not isinstance(given, str) or not given.isascii() or not given.isdecimal() or len(given) > 18:
            raise ValueError('试排版须为非负整数')
        wanted = int(given)
    if wanted != stored:
        raise Conflict('试排版已过期，请重新载入')


def _bind_note(db, proof, line, note_id):
    if type(note_id) is not int or note_id < 1:
        raise ValueError('校记号须为正整数')
    note = next((item for item in list_filed_notes(db, proof)
                 if item.identifier == note_id and item.line == line), None)
    if note is None:
        raise ValueError('须凭同一行的一条已交校记')
    return note


def _save(db, proof, line, version, edits):
    db.execute('''
        INSERT INTO trials (proof, line, version, edits) VALUES (?, ?, ?, ?)
        ON CONFLICT (proof, line) DO UPDATE SET version = excluded.version, edits = excluded.edits
    ''', (proof, line, version, json.dumps(edits, ensure_ascii=False)))


def _outcome(edit, status, reason):
    return EditOutcome(
        edit['note_id'], status, reason, edit['selected'],
        edit['replacement'], edit['reader'], edit['note_text'],
    )


def _materialize(base, edits):
    """Replay the edits over the frozen line, anchoring each one to concrete characters.

    Character identities are stable: base glyphs keep their index, and glyphs written by
    an edit belong to that edit.  An edit stays effective only while the characters it
    first circled still exist, in order, and next to each other.
    """
    chars = [(f'b{position}', glyph) for position, glyph in enumerate(base)]
    outcomes = []
    for order, edit in enumerate(edits):
        if edit['status'] == 'withdrawn':
            outcomes.append(_outcome(edit, 'withdrawn', '已撤回'))
            continue
        identities = [identity for identity, _ in chars]
        positions = []
        missing = None
        for anchor in edit['anchors']:
            if anchor not in identities:
                missing = anchor
                break
            positions.append(identities.index(anchor))
        if missing is not None:
            if any(anchor.startswith('e') for anchor in edit['anchors']):
                reason = '所选的重录字已失去依据'
            else:
                reason = '所选字符不再出现'
            outcomes.append(_outcome(edit, 'paused', reason))
            continue
        if any(positions[index + 1] != positions[index] + 1 for index in range(len(positions) - 1)):
            outcomes.append(_outcome(edit, 'paused', '原选字符不再连续'))
            continue
        start = positions[0]
        written = [(f'e{order}_{offset}', glyph) for offset, glyph in enumerate(edit['replacement'])]
        chars = chars[:start] + written + chars[start + len(positions):]
        outcomes.append(_outcome(edit, 'adopted', ''))
    return chars, tuple(outcomes)


def _text(chars):
    return ''.join(glyph for _, glyph in chars)


def get_trial(db, proof, line):
    base = _base_text(db, proof, line)
    version, edits = _read(db, proof, line)
    chars, outcomes = _materialize(base, edits)
    return TrialState(proof, line, version, base, _text(chars), outcomes)


def edit_trial(db, proof, line, version, note_id, start, stop, replacement):
    if not isinstance(replacement, str):
        raise ValueError('替换文字须为文本')
    with atomic(db):
        base = _base_text(db, proof, line)
        stored_version, edits = _read(db, proof, line)
        _check_version(stored_version, version)
        note = _bind_note(db, proof, line, note_id)
        if any(edit['note_id'] == note_id for edit in edits):
            raise Conflict('此校记已用于本试排')
        chars, _ = _materialize(base, edits)
        text = _text(chars)
        if not (type(start) is int and type(stop) is int and 0 <= start < stop <= len(text)):
            raise ValueError('圈选范围超出所见试排')
        selected = text[start:stop]
        if not selected:
            raise ValueError('须圈选连续非空字符')
        positions = list(range(start, stop))
        anchors = [chars[position][0] for position in positions]
        edits.append({
            'note_id': note_id, 'anchors': anchors, 'replacement': replacement, 'status': 'adopted',
            'reader': note.reader, 'note_text': note.text, 'selected': selected,
        })
        _save(db, proof, line, stored_version + 1, edits)
    return get_trial(db, proof, line)


def withdraw_trial(db, proof, line, version, note_id):
    with atomic(db):
        base = _base_text(db, proof, line)
        stored_version, edits = _read(db, proof, line)
        _check_version(stored_version, version)
        _, outcomes = _materialize(base, edits)
        if any(edit['status'] == 'withdrawn' for edit in edits):
            raise Conflict('每份试排只能撤回一条校记')
        target = next((index for index, edit in enumerate(edits) if edit['note_id'] == note_id), None)
        if target is None:
            raise ValueError('本试排未采用此校记')
        if outcomes[target].status != 'adopted':
            raise Conflict('只能撤回已采用的校记')
        edits[target]['status'] = 'withdrawn'
        _save(db, proof, line, stored_version + 1, edits)
    return get_trial(db, proof, line)


def seal_trial(db, number, proof, line, version):
    identifier(number, '定稿号')
    with atomic(db):
        if db.execute('SELECT 1 FROM editions WHERE number = ?', (number,)).fetchone():
            raise Conflict('定稿号已签出')
        base = _base_text(db, proof, line)
        stored_version, edits = _read(db, proof, line)
        _check_version(stored_version, version)
        frozen = get_proof(db, proof)
        chars, outcomes = _materialize(base, edits)
        text = _text(chars)
        lines = []
        citations = []
        for item in frozen.lines:
            body = text if item.number == line else item.text
            lines.append(EditionLine(len(lines) + 1, item.number, body))
            citations.append(EditionCitation(
                len(lines), item.number, item.revision, item.segment, item.original_position, None,
            ))
        held = HeldTrial(line, text, outcomes)
        result = SealedEdition(number, proof, tuple(lines), (), tuple(citations), held)
        db.execute('INSERT INTO editions VALUES (?, ?, ?)', (
            number, proof, json.dumps(asdict(result), ensure_ascii=False),
        ))
        return result
