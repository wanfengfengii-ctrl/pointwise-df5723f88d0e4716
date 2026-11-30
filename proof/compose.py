from proof.lines import number_lines
from proof.ranges import resolve_excerpt


def compose_proof(db, excerpts):
    rows = []
    for excerpt in excerpts:
        rows.extend(resolve_excerpt(db, excerpt))
    if not rows:
        raise ValueError('稿件至少需要一段摘录')
    return number_lines(rows)
