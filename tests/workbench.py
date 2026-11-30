import json
import unittest
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode

from storage import connect
from tests.pages import Page
from web.app import initialize, open_workbench


class WorkbenchCase(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix='bay-test-')
        self.addCleanup(temporary.cleanup)
        self.database = Path(temporary.name) / 'test.sqlite'
        self.db = connect(self.database)
        self.addCleanup(self.db.close)
        initialize(self.db, sample=True)


class Browser:
    def __init__(self, database, reader='mei'):
        self.database = database
        self.reader = reader

    def __enter__(self):
        self.server = open_workbench(self.database, reader=self.reader)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01})
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def _request(self, method, path, fields=None, discard=False):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            if method == 'GET':
                if fields:
                    path += '?' + urlencode(fields)
                connection.request(method, path)
            else:
                connection.request(method, path, urlencode(fields, doseq=True), {
                    'Content-Type': 'application/x-www-form-urlencoded',
                })
            response = connection.getresponse()
            try:
                # A successful status is observed after the app has committed.
                # The client deliberately abandons the body without reading it.
                return response.status, '' if discard else response.read().decode('utf-8')
            finally:
                response.close()
        finally:
            connection.close()

    def get(self, path, **fields):
        return self._request('GET', path, fields)

    def post(self, path, **fields):
        return self._request('POST', path, fields)

    def send(self, form, **updates):
        return self._request('POST', form.path, form.with_values(**updates))

    def abandon(self, form, **updates):
        return self._request('POST', form.path, form.with_values(**updates), discard=True)[0]

    def sheet(self, proof):
        status, body = self.get('/sheet', proof=proof)
        if status != 200:
            raise AssertionError(f'领稿 {proof} 返回 {status}: {body}')
        return Page(body)


def scenario(case_id, inputs, expected, actual, downstream_expected, downstream_actual, paths, oracle):
    event = {
        'case_id': case_id, 'input': inputs, 'expected': expected, 'actual': actual,
        'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
        'code_paths': paths, 'oracle': oracle,
    }
    print('POINTWISE_SCENARIO ' + json.dumps(event, ensure_ascii=False, sort_keys=True))
