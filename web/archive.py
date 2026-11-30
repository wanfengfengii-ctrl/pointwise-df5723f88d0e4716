from html import escape

from edition.history import get_history
from edition.notes import list_candidates
from web.forms import hidden
from web.trial import _outcomes


def candidate_page(db, proof):
    rows = []
    for candidate in list_candidates(db, proof):
        note = candidate.note
        rows.append(
            f'<li><label><input type="checkbox" name="note_id" value="{note.identifier}">'
            f'第 {note.line} 行 · {escape(candidate.line_text)} · '
            f'{escape(note.reader)} · {escape(note.text)}</label></li>'
        )
    return (
        f'<h1>校样 {escape(proof)} 的正式校记</h1>'
        f'<form id="seal" method="post" action="/seal">{hidden("proof", proof)}'
        f'<ol>{"".join(rows)}</ol>'
        '<label>定稿号 <input name="number" required maxlength="64"></label><button>封定</button></form>'
    )


def archive_page(db, number):
    edition = get_history(db, number)
    lines = []
    for line, citation in zip(edition.lines, edition.citations):
        marker = ' id="trial-text"' if edition.held and line.proof_line == edition.held.line else ''
        lines.append(
            f'<li><p{marker}>{escape(line.text)}</p><small>{escape(citation.revision)} · '
            f'{escape(citation.segment)} · 原录第 {citation.original_position + 1} 行 · '
            f'校样第 {citation.proof_line} 行</small></li>'
        )
    notes = ''.join(
        f'<li>校记 {note.identifier} · {escape(note.reader)} · {escape(note.text)}</li>' for note in edition.notes
    )
    trial = ''
    if edition.held:
        trial = (
            f'<h2>试排 · 校样第 {edition.held.line} 行</h2>'
            f'{_outcomes(edition.held.outcomes)}'
        )
    return (
        f'<h1>定稿 {escape(edition.number)}</h1><p>基准稿 {escape(edition.proof)}</p>'
        f'<ol>{"".join(lines)}</ol>{trial}<h2>采纳校记</h2><ol>{notes}</ol>'
    )
