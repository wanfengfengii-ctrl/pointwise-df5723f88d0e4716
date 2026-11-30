from html import escape
from urllib.parse import urlencode

from proof.freeze import get_proof
from review.disclosure import DisclosureCandidate, process_disclosure
from review.receipts import Association
from source.catalog import get_source
from web.forms import hidden


def _selected_lines(frozen, line_numbers):
    requested = set(line_numbers)
    valid = {line.number for line in frozen.lines}
    if len(requested) != len(line_numbers) or not requested <= valid:
        raise ValueError('所请校样行须存在且各行只选一次')
    return tuple(line for line in frozen.lines if not requested or line.number in requested)


def _candidates(db, frozen, lines, mode):
    sources = {}
    credits = {}
    candidates = []
    for line in lines:
        if line.revision not in sources:
            sources[line.revision] = get_source(db, line.revision)
        source = sources[line.revision]
        if mode != 'credit':
            candidates.append(DisclosureCandidate(
                f'line:{line.number}',
                f'{frozen.proof} 第 {line.number} 行 · 录音 {source.recording} · 片段 {line.segment} · 原录第 {line.original_position + 1} 行',
                Association('source', frozen.proof, source.recording, line.number),
            ))
        if mode != 'source' and source.recording not in credits:
            credits[source.recording] = DisclosureCandidate(
                f'credit:{source.recording}', f'录音 {source.recording} 来自 {source.credit.name}',
                Association('credit', source.recording, source.credit.identifier),
            )
    return (*candidates, *credits.values())


def reveal(db, reader, number, proof, mode, line_numbers=()):
    if mode not in ('source', 'credit', 'both'):
        raise ValueError('未知出处请求类型')
    frozen = get_proof(db, proof)
    lines = _selected_lines(frozen, tuple(line_numbers))
    result = process_disclosure(
        db, reader, number, proof, mode, tuple(line.number for line in lines),
        _candidates(db, frozen, lines, mode),
    )
    return render_disclosure(result)


def _render_fragment(fragment):
    edge = fragment.association
    anchor = f'piece-{fragment.position}'
    line = '' if edge.line is None else f' data-line="{edge.line}"'
    return (
        f'<li id="{anchor}" data-kind="{escape(edge.kind)}" data-subject="{escape(edge.subject)}"'
        f' data-target="{escape(edge.target)}"{line}>'
        f'<a href="#{anchor}">{escape(fragment.text)}</a></li>'
    )


def render_disclosure(result):
    rows = ''.join(_render_fragment(fragment) for fragment in result.issued)
    permalink = escape('/reveal?' + urlencode({'number': result.number}))
    pending = ''
    if result.pending:
        params = ''.join(hidden(key, value) for key, value in (
            ('number', result.number), ('proof', result.proof), ('mode', result.mode),
        ))
        lines = ''.join(hidden('line', line) for line in result.lines)
        pending = (
            f'<p data-pending="{result.pending}">待揭 {result.pending} 项</p>'
            f'<form id="continue" method="post" action="/reveal">{params}{lines}'
            '<button>按原号续办</button></form>'
        )
    return (
        f'<h1>揭名号 {escape(result.number)}</h1><p>原稿 {escape(result.proof)}</p>'
        f'<p><a href="{permalink}">查阅此号已发结果</a></p>'
        f'<ol class="fragments">{rows}</ol>{pending}'
    )
