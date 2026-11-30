from dataclasses import dataclass

from storage import identifier


@dataclass(frozen=True)
class Segment:
    identifier: str
    lines: tuple[str, ...]


def prepare_segments(entries):
    prepared = []
    seen = set()
    for segment_id, lines in entries:
        identifier(segment_id, '片段号')
        if segment_id in seen:
            raise ValueError(f'片段号重复：{segment_id}')
        if isinstance(lines, str):
            raise ValueError('片段须包含按原录顺序排列的文本行')
        lines = tuple(lines)
        if not lines or any(
            not isinstance(line, str) or not line.strip() or '\r' in line or '\n' in line
            for line in lines
        ):
            raise ValueError('原录片段须包含非空文本行')
        seen.add(segment_id)
        prepared.append(Segment(segment_id, lines))
    if not prepared:
        raise ValueError('录音至少需要一个片段')
    return tuple(prepared)
