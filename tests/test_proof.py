from contextlib import closing

from proof.batches import list_batch_proofs
from proof.freeze import freeze, get_proof
from proof.ranges import ExcerptRange
from source.catalog import DuplicateRecording, get_source, record
from storage import Missing, connect
from tests.workbench import Browser, WorkbenchCase, scenario
from web.app import initialize


class ProofTests(WorkbenchCase):
    def test_shared_recording(self):
        def project(proof):
            return [(line.number, line.revision, line.segment, line.original_position, line.text)
                    for line in get_proof(self.db, proof).lines]

        expected = {
            'A': [(1, 'R7-v1', 'r7-bridge', 2, '桥下的潮声一直传到巷口。'),
                  (2, 'R7-v1', 'r7-bridge', 3, '桥面铺的是邻里凑来的青石。'),
                  (3, 'R9-v1', 'r9-map', 0, '馆里的手绘图把老井标在墙角。')],
            'B': [(1, 'R7-v1', 'r7-east', 0, '旧码头清晨先挂一盏灯。'),
                  (2, 'R7-v1', 'r7-east', 1, '天亮后，摆渡人把木板搭到岸上。')],
        }
        actual = {key: project(key) for key in expected}
        self.assertEqual(expected, actual)
        batch = list_batch_proofs(self.db, 'BAY')
        self.assertEqual(('A', 'B'), batch)
        with Browser(self.database) as browser:
            _, a = browser.get('/sheet', proof='A')
            _, b = browser.get('/sheet', proof='B')
        displayed = ['桥下的潮声一直传到巷口。' in a, '旧码头清晨先挂一盏灯。' in b,
                     '旧码头清晨先挂一盏灯。' in a]
        self.assertEqual([True, True, False], displayed)
        scenario('n1', {'A': [['R7', 2, 4], ['R9', 0, 1]], 'B': [['R7', 0, 2]]}, expected, actual,
                 {'batch': ['A', 'B'], 'sheet_text': [True, True, False]},
                 {'batch': batch, 'sheet_text': displayed},
                 ['proof/ranges.py', 'proof/compose.py', 'proof/freeze.py', 'web/reading.py'],
                 '按样例原录文本手数区间，按编排顺序重编号，再直接查两个网页')

    def test_duplicate_recording(self):
        original = get_source(self.db, 'R7-v1')
        with self.assertRaises(DuplicateRecording):
            record(self.db, 'R7', [('changed', ['新正文'])], 'other', '新署名')
        self.assertEqual(original, get_source(self.db, 'R7-v1'))
        new = freeze(self.db, 'C', 'BAY', [ExcerptRange('R7-v1', 0, 1)])
        self.assertEqual('旧码头清晨先挂一盏灯。', new.lines[0].text)
        self.assertEqual('林老师', get_source(self.db, new.lines[0].revision).credit.name)

    def test_empty_or_duplicate_segment(self):
        for entries in ([], [('empty', [])], [('blank', ['   '])], [('s', ['一']), ('s', ['二'])]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                record(self.db, 'RX', entries, 'x', '许老师')
        with self.assertRaises(Missing):
            get_source(self.db, 'RX-v1')
        self.assertEqual('r7-east', get_source(self.db, 'R7-v1').segments[0].identifier)

    def test_repeat_init(self):
        database = self.database.with_name('partial.sqlite')
        with closing(connect(database)) as db:
            initialize(db)
            local = record(db, 'R7', [('local', ['馆藏行一', '馆藏行二', '馆藏行三', '馆藏行四'])], 'x', '实录署名')
            initialize(db, sample=True)
            retained = freeze(db, 'C', 'BAY', [ExcerptRange('R7-v1', 0, 1)])
        with closing(connect(database)) as db:
            initialize(db, sample=True)
            self.assertEqual(local, get_source(db, 'R7-v1'))
            self.assertEqual('周老师', get_source(db, 'R9-v1').credit.name)
            self.assertEqual(('A', 'B', 'C'), list_batch_proofs(db, 'BAY'))
            self.assertEqual(retained, get_proof(db, 'C'))
            self.assertEqual('馆藏行三', get_proof(db, 'A').lines[0].text)

    def test_invalid_range(self):
        source = record(self.db, 'R3', [('s', ['原一', '原二', '原三'])], 'x', '许老师')
        good = freeze(self.db, 'GOOD', 'EXTRA', [ExcerptRange(source.revision, 0, 1)])
        with self.assertRaises(ValueError):
            freeze(self.db, 'BAD', 'EXTRA', [ExcerptRange(source.revision, 0, 1), ExcerptRange(source.revision, 1, 4)])
        self.assertEqual(('GOOD',), list_batch_proofs(self.db, 'EXTRA'))
        self.assertEqual(good, get_proof(self.db, 'GOOD'))
        self.assertEqual(source, get_source(self.db, source.revision))
        with Browser(self.database) as browser:
            self.assertEqual(404, browser.get('/sheet', proof='BAD')[0])

    def test_empty_or_unknown_excerpt(self):
        invalid = (([], ValueError), ([ExcerptRange('R7-v1', 1, 1)], ValueError),
                   ([ExcerptRange('R7-v1', -1, 2)], ValueError), ([ExcerptRange('unknown', 0, 1)], Missing))
        for excerpts, error in invalid:
            with self.subTest(excerpts=excerpts), self.assertRaises(error):
                freeze(self.db, 'BAD', 'BAY', excerpts)
        self.assertEqual(('A', 'B'), list_batch_proofs(self.db, 'BAY'))
