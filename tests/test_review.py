from review.assignments import get_assignment
from review.submissions import get_submission
from tests.pages import Page
from tests.workbench import Browser, WorkbenchCase


class ReviewTests(WorkbenchCase):
    def test_single_review(self):
        with Browser(self.database) as browser:
            page = browser.sheet('A')
            self.assertEqual('open', page.state)
            self.assertEqual(200, browser.send(page.forms['note-2'], text='核实青石来源')[0])
            self.assertEqual(200, browser.send(page.forms['note-1'], text='保留潮声')[0])
            status, filed = browser.send(page.forms['submit'])
            self.assertEqual(200, status)
            self.assertEqual('submitted', Page(filed).state)
            original = get_submission(self.db, 'mei', 'A')
            self.assertEqual([(2, 1, '保留潮声'), (1, 2, '核实青石来源')],
                             [(note.identifier, note.line, note.text) for note in original.notes])
            self.assertEqual(409, browser.send(page.forms['note-1'], text='迟到校记')[0])
            self.assertEqual((200, filed), browser.send(page.forms['submit']))
            self.assertEqual(original, get_submission(self.db, 'mei', 'A'))
            self.assertIsNone(get_assignment(self.db, 'mei', 'B'))

    def test_saved_form(self):
        with Browser(self.database) as browser:
            a = browser.sheet('A')
            b = browser.sheet('B')
            repeated = browser.sheet('A')
            self.assertEqual(a.forms['submit'].fields, repeated.forms['submit'].fields)
            status, saved = browser.send(a.forms['note-1'], text='核实甲的讲解顺序')
            self.assertEqual(200, status)
            self.assertIn('校样 A', saved)
            status, result = browser.send(a.forms['submit'])
            self.assertEqual(200, status)
            self.assertIn('校样 A', result)
            self.assertEqual('submitted', Page(result).state)
            self.assertIsNone(get_submission(self.db, 'mei', 'B'))
            self.assertEqual(200, browser.send(b.forms['note-1'], text='乙稿仍可填写')[0])
            self.assertEqual('open', browser.sheet('B').state)
            self.assertEqual('核实甲的讲解顺序', get_submission(self.db, 'mei', 'A').notes[0].text)

    def test_binding_mismatch_and_unknown_sheet(self):
        with Browser(self.database) as browser:
            original = browser.sheet('A')
            browser.sheet('B')
            self.assertEqual(403, browser.send(original.forms['submit'], proof='B')[0])
            self.assertEqual(403, browser.send(original.forms['note-1'], reader='else', text='错误表单')[0])
            self.assertEqual(400, browser.send(original.forms['submit'], action='note')[0])
            self.assertEqual(404, browser.get('/sheet', proof='missing')[0])
            self.assertIsNone(get_assignment(self.db, 'mei', 'missing'))
            self.assertIsNone(get_submission(self.db, 'mei', 'A'))
            self.assertIsNone(get_submission(self.db, 'mei', 'B'))

    def test_invalid_note(self):
        with Browser(self.database) as browser:
            page = browser.sheet('A')
            self.assertEqual(400, browser.send(page.forms['note-1'], line=99, text='超出校样')[0])
            self.assertEqual(400, browser.send(page.forms['note-1'], text='  ')[0])
            self.assertEqual(200, browser.send(page.forms['submit'])[0])
            self.assertEqual((), get_submission(self.db, 'mei', 'A').notes)
