from html import escape

from edition.trial import get_trial
from web.forms import hidden


STATUS_LABELS = {'adopted': '采用', 'withdrawn': '已撤', 'paused': '暂停'}


def _control(page, identifier):
    return (
        f'<form id="{identifier}" method="post" action="/trial/{identifier.rsplit("-", 1)[-1]}">'
        f'{hidden("proof", page.proof)}{hidden("line", page.line)}{hidden("version", page.version)}'
    )


def _outcomes(outcomes):
    if not outcomes:
        return '<p>尚无试排改动。</p>'
    rows = []
    for edit in outcomes:
        label = STATUS_LABELS[edit.status]
        basis = f' · 依据校记 {edit.note_id} · {escape(edit.reader)} · {escape(edit.note_text)}'
        reason = f' · 暂停依据：{escape(edit.reason)}' if edit.status == 'paused' else ''
        rows.append(
            f'<li data-note-id="{edit.note_id}" data-status="{edit.status}">'
            f'第 {edit.note_id} 号校记 · {label} · 圈选「{escape(edit.selected)}」'
            f'改为「{escape(edit.replacement)}」{basis}{reason}</li>'
        )
    return f'<ol id="trial-outcomes">{"".join(rows)}</ol>'


def trial_page(state):
    edit_form = (
        _control(state, 'trial-edit')
        + '<label>校记号 <input name="note_id" required></label>'
        '<label>起点 <input name="start" required></label>'
        '<label>终点 <input name="stop" required></label>'
        '<label>替换文字 <input name="replacement"></label>'
        '<button>按本条校记改字</button></form>'
    )
    withdraw_form = (
        _control(state, 'trial-withdraw')
        + '<label>校记号 <input name="note_id" required></label>'
        '<button>撤回此条</button></form>'
    )
    seal_form = (
        _control(state, 'trial-seal')
        + '<label>定稿号 <input name="number" required maxlength="64"></label>'
        '<button>签出定稿</button></form>'
    )
    return (
        f'<h1>试排 · 校样 {escape(state.proof)} 第 {state.line} 行</h1>'
        f'<p id="trial-text">{escape(state.text)}</p>'
        f'<h2>试排正文</h2>{_outcomes(state.outcomes)}'
        f'<h2>记一条改动</h2>{edit_form}'
        f'<h2>撤回一条已采用校记</h2>{withdraw_form}'
        f'<h2>签出</h2>{seal_form}'
    )


def render_trial(db, proof, line):
    return trial_page(get_trial(db, proof, line))
