import re
import sqlite3
from contextlib import contextmanager


class Missing(LookupError):
    pass


class Conflict(ValueError):
    pass


def identifier(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', value):
        raise ValueError(f'{label}须使用 1 至 64 位字母、数字、点、横线或下划线，并以字母或数字开头')
    return value


def connect(path):
    db = sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def atomic(db):
    db.execute('BEGIN IMMEDIATE')
    with db:
        yield
