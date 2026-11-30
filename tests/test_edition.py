from contextlib import closing

from edition.history import get_history
from edition.notes import list_candidates
from edition.seal import seal
from proof.freeze import freeze
from proof.ranges import ExcerptRange
from review.assignments import get_assignment
from review.notes import list_draft_notes
from review.submissions import get_submission
from storage import Missing, connect
from tests.pages import Page
from tests.workbench import Browser, WorkbenchCase, scenario


class EditionTests(WorkbenchCase):
    def test_unfiled_note(self):
        with Browser(self.database) as browser:
            a = browser.sheet('A')
            self.assertEqual(200, browser.send(a.forms['note-1'], text='甲的正式校记')[0])
            self.assertEqual(200, browser.send(a.forms['submit'])[0])
        filed = get_submission(self.db, 'mei', 'A').notes[0].identifier
        old = seal(self.db, 'OLD', 'A', [filed])
        with Browser(self.database, reader='yu') as browser:
            a = browser.sheet('A')
            self.assertEqual(200, browser.send(a.forms['note-2'], text='尚未交的校记')[0])
        draft = list_draft_notes(self.db, get_assignment(self.db, 'yu', 'A'))[0].identifier
        with Browser(self.database, reader=None) as desk:
            status, candidates = desk.get('/candidates', proof='A')
            self.assertEqual(200, status)
            self.assertIn('甲的正式校记', candidates)
            self.assertNotIn('尚未交的校记', candidates)
            status, _ = desk.send(Page(candidates).forms['seal'], number='BAD', note_id=[filed, draft])
            self.assertEqual(400, status)
            self.assertEqual(404, desk.get('/history', number='BAD')[0])
            self.assertEqual(200, desk.get('/history', number='OLD')[0])
        self.assertEqual(old, get_history(self.db, 'OLD'))
        self.assertEqual([filed], [item.note.identifier for item in list_candidates(self.db, 'A')])

    def test_other_proof(self):
        with Browser(self.database) as browser:
            b = browser.sheet('B')
            self.assertEqual(200, browser.send(b.forms['note-1'], text='乙稿正式校记')[0])
            self.assertEqual(200, browser.send(b.forms['submit'])[0])
        foreign = get_submission(self.db, 'mei', 'B').notes[0].identifier
        with self.assertRaises(ValueError):
            seal(self.db, 'FOREIGN', 'A', [foreign])
        with self.assertRaises(Missing):
            get_history(self.db, 'FOREIGN')

    def test_frozen_history(self):
        with Browser(self.database) as browser:
            a = browser.sheet('A')
            self.assertEqual(200, browser.send(a.forms['note-2'], text='第二行出处已听核')[0])
            self.assertEqual(200, browser.send(a.forms['note-1'], text='潮声一词保留')[0])
            self.assertEqual(200, browser.send(a.forms['note-1'], text='桥名按原读音')[0])
            self.assertEqual(200, browser.send(a.forms['submit'])[0])
            status, credits = browser.send(a.forms['request-both'], number='SINGLE')
            self.assertEqual(200, status)
            self.assertEqual(0, Page(credits).pending)
            self.assertIn('林老师', credits)
            self.assertIn('周老师', credits)
        with Browser(self.database, reader=None) as desk:
            status, candidates = desk.get('/candidates', proof='A')
            self.assertEqual(200, status)
            status, before_page = desk.send(Page(candidates).forms['seal'], number='E1', note_id=[3, 1, 2])
            self.assertEqual(200, status)
        old = get_history(self.db, 'E1')
        freeze(self.db, 'C', 'BAY', [ExcerptRange('R9-v1', 1, 2), ExcerptRange('R7-v1', 0, 1)])
        successor = seal(self.db, 'E2', 'C')
        self.assertEqual((), successor.notes)
        self.assertEqual('访客可以从东窗看到那条小巷。', successor.lines[0].text)
        expected = [
            ('桥下的潮声一直传到巷口。', 'R7-v1', 'r7-bridge', 2, None),
            ('校记：潮声一词保留', 'R7-v1', 'r7-bridge', 2, 2),
            ('校记：桥名按原读音', 'R7-v1', 'r7-bridge', 2, 3),
            ('桥面铺的是邻里凑来的青石。', 'R7-v1', 'r7-bridge', 3, None),
            ('校记：第二行出处已听核', 'R7-v1', 'r7-bridge', 3, 1),
            ('馆里的手绘图把老井标在墙角。', 'R9-v1', 'r9-map', 0, None),
        ]
        with closing(connect(self.database)) as reopened, Browser(self.database, reader=None) as desk:
            saved = get_history(reopened, 'E1')
            self.assertEqual(old, saved)
            self.assertEqual([2, 3, 1], [note.identifier for note in saved.notes])
            self.assertEqual([1, 1, 1, 2, 2, 3], [citation.proof_line for citation in saved.citations])
            actual = [(line.text, cite.revision, cite.segment, cite.original_position, cite.note_id)
                      for line, cite in zip(saved.lines, saved.citations)]
            self.assertEqual(expected, actual)
            self.assertEqual((200, before_page), desk.get('/history', number='E1'))
            unknown = desk.get('/history', number='absent')[0]
            self.assertEqual(404, unknown)
        scenario('n8', {'proof': 'A', 'selected': [3, 1, 2], 'later_proof': 'C'}, expected, actual,
                 {'previous_page_same': True, 'unknown_status': 404},
                 {'previous_page_same': old == saved, 'unknown_status': unknown},
                 ['edition/apply.py', 'edition/provenance.py', 'edition/seal.py', 'edition/history.py', 'web/archive.py'],
                 '按样例手排基准行与附注，逐行核对固定原录及重开后的旧定稿')
