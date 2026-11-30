from dataclasses import dataclass

from source.catalog import get_source


@dataclass(frozen=True)
class ExcerptRange:
    revision: str
    start: int
    stop: int


@dataclass(frozen=True)
class OriginalLine:
    revision: str
    segment: str
    position: int
    text: str


def resolve_excerpt(db, excerpt):
    source = get_source(db, excerpt.revision)
    ordered = [
        (segment.identifier, text)
        for segment in source.segments
        for text in segment.lines
    ]
    start, stop = excerpt.start, excerpt.stop
    if type(start) is not int or type(stop) is not int or not 0 <= start < stop <= len(ordered):
        raise ValueError(f'修订 {source.revision} 的摘录范围须满足 0 ≤ 起点 < 终点 ≤ {len(ordered)}')
    return tuple(
        OriginalLine(source.revision, segment, position, text)
        for position, (segment, text) in enumerate(ordered[start:stop], start)
    )
