import argparse
import json
from contextlib import closing
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory

from proof.freeze import freeze, get_proof
from proof.ranges import ExcerptRange
from review.submissions import get_submission
from source.catalog import get_recording, record
from storage import Missing, connect
from tests.pages import Page
from tests.workbench import Browser
from web.app import initialize, main as workbench

BASE = "请由西侧门入场，图上另写『由侧门』。"
TAIL = "看完手绘图请向前走。"
SAME = "先读甲再读甲。"
NOTES = ("入口指引拟删西字", "入口指引拟改用从正", "用进馆代入场", "另把从正改为经东")
SAME_NOTES = ("首个甲同文重录", "只改刚重录的那个甲")


def seed(db):
    initialize(db, sample=True)
    original = get_recording(db, "ENTRY")
    if original is None:
        original = record(db, "ENTRY", [("foyer", [BASE, TAIL, SAME])], "guide", "馆藏抄录")
    for proof, start, stop in (("ENTRY-PROOF", 0, 2), ("SAME-PROOF", 2, 3)):
        try:
            get_proof(db, proof)
        except Missing:
            freeze(db, proof, "WITHDRAW", [ExcerptRange(original.revision, start, stop)])


def expect(actual, wanted):
    if actual != wanted:
        raise AssertionError(f"期望 {wanted!r}，实际 {actual!r}")


def response(result, code=200):
    status, body = result
    if status != code:
        raise AssertionError(f"期望 HTTP {code}，实际 HTTP {status}\n{body}")
    return body


def file_notes(database, proof, texts):
    with Browser(database) as reader:
        page = reader.sheet(proof)
        for text in texts:
            response(reader.send(page.forms["note-1"], text=text))
        response(reader.send(page.forms["submit"]))
    with closing(connect(database)) as db:
        return tuple(note.identifier for note in get_submission(db, "mei", proof).notes)


def check_ordinary(body):
    fragments = (BASE, TAIL, "校记：" + NOTES[1], "校记：" + NOTES[2], "ENTRY-v1", "foyer", "原录第 1 行")
    for fragment in fragments:
        expect(fragment in body, True)


def ordinary(database, ids):
    with Browser(database, reader=None) as desk:
        candidates = Page(response(desk.get("/candidates", proof="ENTRY-PROOF")))
        response(desk.send(candidates.forms["seal"], number="OLD", note_id=ids[1:3]))
    with Browser(database, reader=None) as desk:
        check_ordinary(response(desk.get("/history", number="OLD")))
    print(json.dumps({"number": "OLD", "body_line": BASE, "filed_as_annotations": list(ids[1:3])}, ensure_ascii=False))


class TrialView(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.parts = []
        self.states = {}
        self.paragraph = False
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "p" and attrs.get("id") == "trial-text":
            self.paragraph = True
        if "data-note-id" in attrs and "data-status" in attrs:
            self.states[int(attrs["data-note-id"])] = attrs["data-status"]

    def handle_endtag(self, tag):
        if tag == "p":
            self.paragraph = False

    def handle_data(self, data):
        if self.paragraph:
            self.parts.append(data)


def observe(body, text, states):
    view = TrialView(body)
    expect("".join(view.parts).strip(), text)
    expect(view.states, states)
    return Page(body)


def edit(desk, page, note_id, start, stop, replacement):
    return response(desk.send(page.forms["trial-edit"], note_id=note_id, start=start, stop=stop, replacement=replacement))


def feature(database, ids):
    first, cross, independent, dependent = ids
    before_text = "请经东门进馆，图上另写『由侧门』。"
    after_text = "请由西侧门进馆，图上另写『由侧门』。"
    before_status = dict.fromkeys(ids, "adopted")
    after_status = {first: "withdrawn", cross: "paused", independent: "adopted", dependent: "paused"}
    same, consume = file_notes(database, "SAME-PROOF", SAME_NOTES)
    with Browser(database, reader=None) as desk:
        initial = observe(response(desk.get("/trial", proof="ENTRY-PROOF", line=1)), BASE, {})
        first_body = edit(desk, initial, first, 2, 3, "")
        old_page = observe(first_body, BASE.replace("西", "", 1), {first: "adopted"})
        crossed = Page(edit(desk, old_page, cross, 1, 3, "从正"))
        response(desk.send(old_page.forms["trial-edit"], note_id=dependent, start=1, stop=3, replacement="经东"), 409)
        response(desk.send(old_page.forms["trial-withdraw"], note_id=first), 409)
        updated = Page(edit(desk, crossed, independent, 4, 6, "进馆"))
        before = observe(edit(desk, updated, dependent, 1, 3, "经东"), before_text, before_status)
        observe(response(desk.send(before.forms["trial-seal"], number="E1")), before_text, before_status)
        current = observe(response(desk.get("/trial", proof="ENTRY-PROOF", line=1)), before_text, before_status)
        after = observe(response(desk.send(current.forms["trial-withdraw"], note_id=first)), after_text, after_status)
        response(desk.send(current.forms["trial-seal"], number="STALE"), 409)
        response(desk.get("/history", number="STALE"), 404)
        observe(response(desk.send(after.forms["trial-seal"], number="E2")), after_text, after_status)
        page = observe(response(desk.get("/trial", proof="SAME-PROOF", line=1)), SAME, {})
        page = observe(edit(desk, page, same, 2, 3, "甲"), SAME, {same: "adopted"})
        page = observe(edit(desk, page, consume, 2, 3, "乙"), "先读乙再读甲。", {same: "adopted", consume: "adopted"})
        observe(response(desk.send(page.forms["trial-withdraw"], note_id=same)), SAME, {same: "withdrawn", consume: "paused"})
    with Browser(database, reader=None) as desk:
        for number, text, states in (("E1", before_text, before_status), ("E2", after_text, after_status)):
            body = response(desk.get("/history", number=number))
            observe(body, text, states)
            for fragment in (TAIL, "ENTRY-v1", "foyer", "原录第 1 行", "原录第 2 行"):
                expect(fragment in body, True)
            print(json.dumps({"number": number, "body_line": text, "note_states": states}, ensure_ascii=False))
        check_ordinary(response(desk.get("/history", number="OLD")))


def main():
    parser = argparse.ArgumentParser(description="正文试排业务样例")
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("baseline")
    sub.add_parser("feature")
    fixture = sub.add_parser("fixture")
    serve = sub.add_parser("serve")
    for command in (fixture, serve):
        command.add_argument("--db", type=Path, required=True)
    serve.add_argument("--host", choices=["127.0.0.1"], required=True)
    serve.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    if args.mode in ("fixture", "serve"):
        with closing(connect(args.db)) as db:
            seed(db)
        if args.mode == "serve":
            workbench(["serve", "--db", str(args.db), "--desk", "--port", str(args.port)])
        return
    with TemporaryDirectory(prefix="bay-trial-") as folder:
        database = Path(folder) / "bay.sqlite"
        with closing(connect(database)) as db:
            seed(db)
        ids = file_notes(database, "ENTRY-PROOF", NOTES)
        ordinary(database, ids)
        if args.mode == "feature":
            feature(database, ids)


if __name__ == "__main__":
    main()
