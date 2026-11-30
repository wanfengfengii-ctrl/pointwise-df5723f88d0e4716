from collections import defaultdict
from html import escape

from proof.freeze import get_proof
from review.assignments import claim_review, get_assignment
from review.notes import list_draft_notes, save_note
from review.submissions import get_submission, submit_review
from web.forms import hidden, parse_proof_form, render_proof_form


def _request_form(proof, mode, label):
    return (
        f'<form id="request-{mode}" method="post" action="/reveal">'
        f'{hidden("proof", proof)}{hidden("mode", mode)}'
        '<label>揭名号 <input name="number" required maxlength="64"></label>'
        f'<button>{label}</button></form>'
    )


def _render(db, reader, proof, notice=''):
    assignment = get_assignment(db, reader, proof)
    frozen = get_proof(db, proof)
    submission = get_submission(db, reader, proof)
    notes = submission.notes if submission else list_draft_notes(db, assignment)
    by_line = defaultdict(list)
    for item in notes:
        by_line[item.line].append(item)
    rows = []
    for line in frozen.lines:
        saved = ''.join(
            f'<li data-note="{item.identifier}">{escape(item.text)}</li>' for item in by_line[line.number]
        )
        form = '' if submission else render_proof_form(assignment, 'note', line.number)
        rows.append(f'<li><p>{escape(line.text)}</p><ul class="notes">{saved}</ul>{form}</li>')
    state = 'submitted' if submission else 'open'
    label = '已交卷' if submission else '盲校中'
    message = f'<p role="status">{escape(notice)}</p>' if notice else ''
    submit_form = '' if submission else render_proof_form(assignment, 'submit')
    return (
        f'<h1>校样 {escape(proof)}</h1><p data-state="{state}">{label}</p>{message}'
        f'<ol class="proof">{"".join(rows)}</ol>{submit_form}'
        '<h2>出处</h2>' + _request_form(proof, 'source', '领取匿名出处')
        + _request_form(proof, 'both', '办理出处与署名')
    )


def sheet(db, reader, proof):
    claim_review(db, reader, proof)
    return _render(db, reader, proof)


def _bound(fields, reader, action):
    form = parse_proof_form(fields, action)
    if form.reader != reader:
        raise PermissionError('原页与当前校读员不符')
    return form


def note(db, reader, fields):
    form = _bound(fields, reader, 'note')
    saved = save_note(db, reader, form.proof, form.token, form.line, form.text)
    return _render(db, reader, form.proof, f'已登记校记 {saved.identifier}')


def submit(db, reader, fields):
    form = _bound(fields, reader, 'submit')
    submit_review(db, reader, form.proof, form.token)
    return _render(db, reader, form.proof)
