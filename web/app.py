import argparse
import json
from contextlib import closing
from dataclasses import asdict
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode, urlsplit

from edition.history import get_history
from edition.seal import init_editions, seal
from edition.trial import edit_trial, get_trial, init_trials, seal_trial, withdraw_trial
from proof.batches import init_batches, list_batch_proofs
from proof.freeze import freeze, get_proof, init_proofs
from proof.ranges import ExcerptRange
from review.assignments import get_assignment, init_assignments
from review.disclosure import get_disclosure, init_disclosures
from review.notes import init_review_notes
from review.receipts import init_receipts
from review.submissions import get_submission, init_submissions
from source.catalog import DuplicateRecording, get_recording, record
from source.revisions import init_recordings
from storage import Conflict, Missing, connect, identifier
from web.archive import archive_page, candidate_page
from web.forms import fields_from, nonnegative_integer, one, positive_integer
from web.reading import note, sheet, submit
from web.reveal import render_disclosure, reveal
from web.trial import trial_page


SAMPLE_PATH = Path(__file__).resolve().parent.parent / 'samples' / 'bay.json'
STYLESHEET = Path(__file__).with_name('style.css')


def seed_samples(db):
    sample = json.loads(SAMPLE_PATH.read_text(encoding='utf-8'))
    for item in sample['recordings']:
        if get_recording(db, item['recording']) is None:
            try:
                record(db, item['recording'], item['segments'], item['credit_id'], item['credit_name'])
            except DuplicateRecording:
                # Another instance completed the same registration.
                get_recording(db, item['recording'])
    for item in sample['proofs']:
        try:
            get_proof(db, item['proof'])
        except Missing:
            excerpts = [
                ExcerptRange(get_recording(db, recording).revision, start, stop)
                for recording, start, stop in item['excerpts']
            ]
            try:
                freeze(db, item['proof'], item['batch'], excerpts)
            except Conflict:
                get_proof(db, item['proof'])


def initialize(db, sample=False):
    with db:
        init_recordings(db)
        init_proofs(db)
        init_batches(db)
        init_assignments(db)
        init_review_notes(db)
        init_submissions(db)
        init_disclosures(db)
        init_receipts(db)
        init_editions(db)
        init_trials(db)
    if sample:
        seed_samples(db)


def _document(content):
    return (
        '<!doctype html><html lang="zh-Hans"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>桥湾社区口述史馆</title><link rel="stylesheet" href="/style.css"></head><body>'
        '<header><a href="/">桥湾社区口述史馆</a></header>'
        f'<main>{content}</main></body></html>'
    ).encode('utf-8')


def _reader_home(db, reader, batch):
    links = []
    for proof in list_batch_proofs(db, batch):
        href = escape('/sheet?' + urlencode({'proof': proof}))
        links.append(f'<li><a href="{href}">校样 {escape(proof)}</a></li>')
    lineup = f'<ul>{"".join(links)}</ul>' if links else '<p>此批暂无校样。</p>'
    return (
        f'<h1>校读工作台</h1><p>校读员 {escape(reader)}</p>'
        f'<form method="get" action="/"><label>批次 <input name="batch" value="{escape(batch)}"></label>'
        f'<button>查看校样</button></form>{lineup}'
        '<form method="get" action="/reveal"><label>揭名号 <input name="number" required></label>'
        '<button>查阅已发结果</button></form>'
    )


def _desk_home():
    return (
        '<h1>馆员定稿</h1><form method="get" action="/candidates">'
        '<label>基准稿号 <input name="proof" required></label><button>查看正式校记</button></form>'
        '<form method="get" action="/history"><label>定稿号 <input name="number" required></label>'
        '<button>核回定稿</button></form>'
        '<form method="get" action="/trial"><label>试排稿号 <input name="proof" required></label>'
        '<label>行号 <input name="line" required></label><button>办理正文试排</button></form>'
    )


class WorkbenchHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        self._handle('GET')

    def do_POST(self):
        self._handle('POST')

    def _form(self):
        if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
            raise ValueError('请用原生表单提交')
        size = int(self.headers.get('Content-Length', '0'))
        if not 0 < size <= 262144:
            raise ValueError('表单正文长度无效')
        return fields_from(self.rfile.read(size).decode('utf-8'))

    def _reader_route(self, db, reader, method, path, fields):
        if method == 'GET':
            if path == '/':
                return _reader_home(db, reader, one(fields, 'batch', 'BAY'))
            if path == '/sheet':
                return sheet(db, reader, one(fields, 'proof'))
            if path == '/reveal':
                return render_disclosure(get_disclosure(db, reader, one(fields, 'number')))
        if method == 'POST':
            if path == '/note':
                return note(db, reader, fields)
            if path == '/submit':
                return submit(db, reader, fields)
            if path == '/reveal':
                lines = tuple(positive_integer(value) for value in fields.get('line', ()))
                return reveal(db, reader, one(fields, 'number'), one(fields, 'proof'), one(fields, 'mode'), lines)
        raise Missing('找不到校读页面')

    def _desk_route(self, db, method, path, fields):
        if method == 'GET':
            if path == '/':
                return _desk_home()
            if path == '/candidates':
                return candidate_page(db, one(fields, 'proof'))
            if path == '/history':
                return archive_page(db, one(fields, 'number'))
            if path == '/trial':
                return trial_page(get_trial(db, one(fields, 'proof'), positive_integer(one(fields, 'line'))))
        if method == 'POST' and path == '/seal':
            number = one(fields, 'number')
            selected = tuple(positive_integer(value) for value in fields.get('note_id', ()))
            seal(db, number, one(fields, 'proof'), selected)
            return archive_page(db, number)
        if method == 'POST' and path == '/trial/edit':
            trial = edit_trial(
                db, one(fields, 'proof'), positive_integer(one(fields, 'line')),
                one(fields, 'version'), positive_integer(one(fields, 'note_id')),
                nonnegative_integer(one(fields, 'start')), nonnegative_integer(one(fields, 'stop')),
                one(fields, 'replacement'),
            )
            return trial_page(trial)
        if method == 'POST' and path == '/trial/withdraw':
            trial = withdraw_trial(
                db, one(fields, 'proof'), positive_integer(one(fields, 'line')),
                one(fields, 'version'), positive_integer(one(fields, 'note_id')),
            )
            return trial_page(trial)
        if method == 'POST' and path == '/trial/seal':
            number = one(fields, 'number')
            seal_trial(
                db, number, one(fields, 'proof'), positive_integer(one(fields, 'line')),
                one(fields, 'version'),
            )
            return archive_page(db, number)
        raise Missing('找不到馆员页面')

    def _response(self, code, kind, body):
        try:
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _handle(self, method):
        try:
            url = urlsplit(self.path)
            if method == 'GET' and url.path == '/style.css':
                self._response(200, 'text/css; charset=utf-8', STYLESHEET.read_bytes())
                return
            fields = fields_from(url.query) if method == 'GET' else self._form()
            with closing(connect(self.server.database)) as db:
                reader = self.server.reader
                if reader is None:
                    content = self._desk_route(db, method, url.path, fields)
                else:
                    content = self._reader_route(db, reader, method, url.path, fields)
        except Missing as error:
            code, content = 404, f'<h1>未找到</h1><p>{escape(str(error))}</p>'
        except PermissionError as error:
            code, content = 403, f'<h1>不可办理</h1><p>{escape(str(error))}</p>'
        except Conflict as error:
            code, content = 409, f'<h1>请求冲突</h1><p>{escape(str(error))}</p>'
        except ValueError as error:
            code, content = 400, f'<h1>不可提交</h1><p>{escape(str(error))}</p>'
        else:
            code = 200
        self._response(code, 'text/html; charset=utf-8', _document(content))


class WorkbenchServer(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self, database, reader, port):
        self.database = database
        self.reader = reader
        super().__init__(('127.0.0.1', port), WorkbenchHandler)


def open_workbench(database, reader='mei', port=0, sample=False):
    if reader is not None:
        identifier(reader, '校读员')
    with closing(connect(database)) as db:
        initialize(db, sample)
    return WorkbenchServer(database, reader, port)


def _demo():
    with TemporaryDirectory(prefix='bay-demo-') as directory:
        with closing(connect(Path(directory) / 'bay.sqlite')) as db:
            initialize(db, sample=True)
            sheet(db, 'mei', 'A')
            sheet(db, 'mei', 'B')
            forms = {
                proof: {key: [value] for key, value in (
                    ('reader', 'mei'), ('proof', proof), ('token', get_assignment(db, 'mei', proof).token),
                )}
                for proof in ('A', 'B')
            }
            reveal(db, 'mei', 'B-source', 'B', 'source')
            note(db, 'mei', dict(forms['A'], action=['note'], line=['1'], text=['请保留桥名的原读音']))
            submit(db, 'mei', dict(forms['A'], action=['submit']))
            reveal(db, 'mei', 'A-reveal', 'A', 'both', (1, 3))
            initial = get_disclosure(db, 'mei', 'A-reveal')
            submit(db, 'mei', dict(forms['B'], action=['submit']))
            reveal(db, 'mei', 'A-reveal', 'A', 'both', (1, 3))
            complete = get_disclosure(db, 'mei', 'A-reveal')
            identifiers = [item.identifier for item in get_submission(db, 'mei', 'A').notes]
            seal(db, 'BAY-ED1', 'A', identifiers)
            edition = get_history(db, 'BAY-ED1')
            print(json.dumps({
                'proofs': [asdict(get_proof(db, proof)) for proof in list_batch_proofs(db, 'BAY')],
                'first_disclosure': asdict(initial),
                'continued_disclosure': asdict(complete),
                'archived_edition': asdict(edition),
            }, ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description='桥湾社区口述史馆校读工作台')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('demo', help='在临时库演示校读、揭名和定稿')
    initialize_parser = commands.add_parser('init', help='初始化馆内库')
    serve = commands.add_parser('serve', help='启动本机工作台')
    for command in (initialize_parser, serve):
        command.add_argument('--db', type=Path, required=True)
        command.add_argument('--sample', action='store_true')
    mode = serve.add_mutually_exclusive_group()
    mode.add_argument('--reader', default='mei')
    mode.add_argument('--desk', action='store_true')
    serve.add_argument('--port', type=int, default=8080)
    args = parser.parse_args(argv)
    if args.command == 'demo':
        _demo()
    elif args.command == 'init':
        with closing(connect(args.db)) as db:
            initialize(db, args.sample)
    else:
        reader = None if args.desk else args.reader
        with open_workbench(args.db, reader, args.port, args.sample) as server:
            print(f'http://127.0.0.1:{server.server_port}/', flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == '__main__':
    main()
