from source.credits import prepare_credit
from source.revisions import RecordingRevision, find_recording, insert_revision, load_revision
from source.segments import prepare_segments
from storage import Conflict, Missing, atomic, identifier


class DuplicateRecording(Conflict):
    pass


def record(db, recording, segments, credit_id, credit_name):
    identifier(recording, '录音号')
    revision = RecordingRevision(
        f'{recording}-v1', recording, prepare_credit(credit_id, credit_name), prepare_segments(segments),
    )
    with atomic(db):
        if find_recording(db, recording) is not None:
            raise DuplicateRecording(f'录音已登记：{recording}')
        insert_revision(db, revision)
    return revision


def get_source(db, revision):
    source = load_revision(db, revision)
    if source is None:
        raise Missing(f'找不到原录修订：{revision}')
    return source


def get_recording(db, recording):
    return find_recording(db, recording)
