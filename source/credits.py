from dataclasses import dataclass

from storage import identifier


@dataclass(frozen=True)
class Credit:
    identifier: str
    name: str


def prepare_credit(credit_id, name):
    identifier(credit_id, '署名号')
    if not isinstance(name, str) or not name.strip():
        raise ValueError('署名不能为空')
    return Credit(credit_id, name.strip())
