from contextlib import closing
from html import unescape
from urllib.parse import unquote

from review.disclosure import get_disclosure
from review.receipts import list_issued_associations, read_issued
from review.submissions import get_submission
from storage import connect
from tests.pages import Page
from tests.workbench import Browser, WorkbenchCase, scenario
from web.app import initialize


LEAK = 'BLIND_ATTRIBUTION_LEAK'
SAFE_A = [('source', 'A', 'R7', '1'), ('source', 'A', 'R9', '3'), ('credit', 'R9', 'zhou', None)]
R7_CREDIT = ('credit', 'R7', 'lin', None)
B_SOURCE = ('source', 'B', 'R7', '1')


class DisclosureTests(WorkbenchCase):
    def _assert_blind(self, body):
        decoded = unescape(unquote(body))
        self.assertNotIn('林老师', decoded, LEAK)
        self.assertNotIn(R7_CREDIT, Page(decoded).fragments, LEAK)
        for href in Page(body).links:
            self.assertNotIn('lin', unquote(href), LEAK)

    def test_shared_source(self):
        with Browser(self.database) as browser:
            a = browser.sheet('A')
            b = browser.sheet('B')
            status, anonymous = browser.send(b.forms['request-source'], number='B-1', line=[1])
            self.assertEqual(200, status)
            self.assertEqual([B_SOURCE], Page(anonymous).fragments)
            self.assertEqual(200, browser.send(a.forms['submit'])[0])
            status, first = browser.send(a.forms['request-both'], number='Q1', line=[1, 3])
            self.assertEqual(200, status)
            self._assert_blind(first)
            page = Page(first)
            self.assertEqual(SAFE_A, page.fragments)
            self.assertEqual(1, page.pending)
            self.assertIn('录音 R7', first)
            self.assertIn('录音 R9 来自 周老师', first)
            self.assertEqual(['#piece-1', '#piece-2', '#piece-3'], [href for href in page.links if href.startswith('#')])
            original = read_issued(self.db, 'Q1')
            self.assertEqual(SAFE_A, [(item.association.kind, item.association.subject, item.association.target,
                                      str(item.association.line) if item.association.line else None) for item in original])
            self.assertIsNotNone(get_submission(self.db, 'mei', 'A'))
            self.assertIsNone(get_submission(self.db, 'mei', 'B'))
            self.assertEqual(200, browser.send(b.forms['submit'])[0])
            self.assertEqual((200, first), browser.get('/reveal', number='Q1'))
            status, continued = browser.send(page.forms['continue'])
            self.assertEqual(200, status)
            after = Page(continued)
            self.assertEqual([*SAFE_A, R7_CREDIT], after.fragments)
            self.assertEqual(0, after.pending)
            self.assertIn('录音 R7 来自 林老师', continued)
            self.assertEqual(original, read_issued(self.db, 'Q1')[:3])
            self.assertIsNotNone(get_submission(self.db, 'mei', 'B'))
        scenario('n5', {'prior': B_SOURCE, 'request': ['A', 'both', [1, 3]], 'first_submitted': ['A']},
                 {'visible': SAFE_A, 'pending': 1}, {'visible': page.fragments, 'pending': page.pending},
                 {'after_B': [*SAFE_A, R7_CREDIT], 'pending': 0},
                 {'after_B': after.fragments, 'pending': after.pending},
                 ['review/disclosure.py', 'review/receipts.py', 'web/reveal.py', 'web/reading.py'],
                 '手工由乙第一行匹配 R7，只暂扣 R7 的署名，直接核对页面与正式片段')

    def test_lost_page_reply(self):
        for replay_first in (True, False):
            with self.subTest(replay_first=replay_first):
                database = self.database.with_name(f'lost-{int(replay_first)}.sqlite')
                with closing(connect(database)) as db:
                    initialize(db, sample=True)
                    with Browser(database) as browser:
                        b = browser.sheet('B')
                        a = browser.sheet('A')
                        self.assertEqual(200, browser.send(a.forms['submit'])[0])
                        self.assertEqual(200, browser.abandon(b.forms['request-source'], number='LOST', line=[1]))
                        saved = read_issued(db, 'LOST')
                        self.assertEqual(1, len(saved))
                        self.assertEqual('B 第 1 行 · 录音 R7 · 片段 r7-east · 原录第 1 行', saved[0].text)
                with closing(connect(database)) as reopened, Browser(database) as browser:
                    self.assertEqual(saved, read_issued(reopened, 'LOST'))
                    self.assertIn(saved[0].association, list_issued_associations(reopened, 'mei'))
                    if replay_first:
                        self._check_lost_body(browser, saved[0].text)
                    status, first = browser.send(a.forms['request-both'], number='LATER', line=[1, 3])
                    self.assertEqual(200, status)
                    self._assert_blind(first)
                    self.assertEqual(SAFE_A, Page(first).fragments)
                    self.assertEqual(1, get_disclosure(reopened, 'mei', 'LATER').pending)
                    if not replay_first:
                        self._check_lost_body(browser, saved[0].text)
                    self.assertEqual(409, browser.send(b.forms['request-source'], number='LOST', line=[2])[0])
                    self.assertEqual(409, browser.send(a.forms['request-both'], number='LOST', line=[1])[0])
                    self.assertEqual(saved, read_issued(reopened, 'LOST'))
                    self.assertEqual(200, browser.send(b.forms['submit'])[0])
                    status, complete = browser.send(Page(first).forms['continue'])
                    self.assertEqual(200, status)
                    self.assertEqual([*SAFE_A, R7_CREDIT], Page(complete).fragments)

    def _check_lost_body(self, browser, text):
        status, recalled = browser.get('/reveal', number='LOST')
        self.assertEqual(200, status)
        self.assertEqual([B_SOURCE], Page(recalled).fragments)
        self.assertIn(text, recalled)
        status, replay = browser.post('/reveal', number='LOST', proof='B', mode='source', line=[1])
        self.assertEqual((200, recalled), (status, replay))

    def test_submitted_first(self):
        with Browser(self.database) as browser:
            a = browser.sheet('A')
            b = browser.sheet('B')
            self.assertEqual(200, browser.send(b.forms['request-source'], number='B-src')[0])
            self.assertEqual(200, browser.send(a.forms['submit'])[0])
            self.assertEqual(200, browser.send(b.forms['submit'])[0])
            status, page = browser.send(a.forms['request-both'], number='Q', line=[1, 3])
            self.assertEqual(200, status)
            self.assertEqual([*SAFE_A[:2], R7_CREDIT, SAFE_A[2]], Page(page).fragments)
            self.assertEqual(0, Page(page).pending)
            self.assertIsNotNone(get_submission(self.db, 'mei', 'A'))
            self.assertIsNotNone(get_submission(self.db, 'mei', 'B'))

    def test_all_wait_and_same_number_binding(self):
        with Browser(self.database) as browser:
            a = browser.sheet('A')
            b = browser.sheet('B')
            self.assertEqual(200, browser.send(b.forms['request-source'], number='B-src')[0])
            self.assertEqual(200, browser.send(a.forms['submit'])[0])
            status, waiting = browser.post('/reveal', proof='A', number='ONLY', mode='credit', line=[1])
            self.assertEqual(200, status)
            self._assert_blind(waiting)
            self.assertEqual([], Page(waiting).fragments)
            self.assertEqual(1, Page(waiting).pending)
            self.assertEqual((), read_issued(self.db, 'ONLY'))
            self.assertEqual(409, browser.post('/reveal', proof='A', number='ONLY', mode='credit', line=[3])[0])
            self.assertEqual((200, waiting), browser.get('/reveal', number='ONLY'))
            with Browser(self.database, 'other') as other:
                other_a = other.sheet('A')
                self.assertEqual(200, other.send(other_a.forms['submit'])[0])
                self.assertEqual(404, other.get('/reveal', number='ONLY')[0])
                self.assertEqual(409, other.post('/reveal', proof='A', number='ONLY', mode='credit', line=[1])[0])
                status, own = other.post('/reveal', proof='A', number='OTHER', mode='credit', line=[1])
                self.assertEqual(200, status)
                self.assertEqual([R7_CREDIT], Page(own).fragments)
            self.assertEqual(200, browser.send(b.forms['submit'])[0])
            status, done = browser.send(Page(waiting).forms['continue'])
            self.assertEqual(200, status)
            self.assertEqual([R7_CREDIT], Page(done).fragments)

    def test_prior_credit_blocks_later_anonymous_link(self):
        with Browser(self.database) as browser:
            a = browser.sheet('A')
            self.assertEqual(200, browser.send(a.forms['submit'])[0])
            status, credited = browser.post('/reveal', proof='A', number='FIRST', mode='credit', line=[1])
            self.assertEqual(200, status)
            self.assertEqual([R7_CREDIT], Page(credited).fragments)
            b = browser.sheet('B')
            status, waiting = browser.send(b.forms['request-source'], number='SECOND', line=[1])
            self.assertEqual(200, status)
            self.assertEqual([], Page(waiting).fragments)
            self.assertEqual(1, Page(waiting).pending)
            self.assertEqual(200, browser.send(b.forms['submit'])[0])
            status, allowed = browser.send(Page(waiting).forms['continue'])
            self.assertEqual(200, status)
            self.assertEqual([B_SOURCE], Page(allowed).fragments)
