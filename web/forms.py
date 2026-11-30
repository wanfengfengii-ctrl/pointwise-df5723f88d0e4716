from dataclasses import dataclass
from html import escape
from urllib.parse import parse_qs


@dataclass(frozen=True)
class BoundProofForm:
    reader: str
    proof: str
    token: str
    action: str
    line: int | None = None
    text: str = ''


def hidden(name, value):
    return f'<input type="hidden" name="{escape(name)}" value="{escape(str(value))}">'


def fields_from(encoded):
    return parse_qs(encoded, keep_blank_values=True, strict_parsing=True, errors='strict', max_num_fields=4096)


def one(fields, name, default=None):
    values = fields.get(name)
    if values is None and default is not None:
        return default
    if values is None or len(values) != 1:
        raise ValueError(f'缺少单一字段：{name}')
    return values[0]


def positive_integer(value):
    if not value.isascii() or not value.isdecimal() or len(value) > 18 or int(value) < 1:
        raise ValueError('号码须为正整数')
    return int(value)


def nonnegative_integer(value):
    if not value.isascii() or not value.isdecimal() or len(value) > 18:
        raise ValueError('号码须为非负整数')
    return int(value)


def render_proof_form(assignment, action, line=None):
    common = ''.join(hidden(key, value) for key, value in (
        ('reader', assignment.reader), ('proof', assignment.proof), ('token', assignment.token), ('action', action),
    ))
    if action == 'note':
        return (
            f'<form id="note-{line}" method="post" action="/note">{common}{hidden("line", line)}'
            f'<label>第 {line} 行校记<textarea name="text" required></textarea></label>'
            '<button>保存校记</button></form>'
        )
    if action == 'submit':
        return f'<form id="submit" method="post" action="/submit">{common}<button>确认交卷</button></form>'
    raise ValueError('未知校读动作')


def parse_proof_form(fields, action):
    if action not in ('note', 'submit') or one(fields, 'action') != action:
        raise ValueError('表单动作不符')
    reader, proof, token = (one(fields, key) for key in ('reader', 'proof', 'token'))
    if action == 'note':
        return BoundProofForm(reader, proof, token, action, positive_integer(one(fields, 'line')), one(fields, 'text'))
    return BoundProofForm(reader, proof, token, action)
