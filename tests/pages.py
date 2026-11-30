from dataclasses import dataclass, field
from html.parser import HTMLParser


@dataclass
class Form:
    path: str
    fields: list[tuple[str, str]] = field(default_factory=list)

    def with_values(self, **updates):
        pairs = [(name, value) for name, value in self.fields if name not in updates]
        for name, value in updates.items():
            values = value if isinstance(value, (list, tuple)) else [value]
            pairs.extend((name, str(item)) for item in values)
        return pairs


class Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.forms = {}
        self.links = []
        self.fragments = []
        self.state = None
        self.pending = 0
        self._form = None
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == 'form' and attrs.get('id'):
            if attrs.get('method') == 'post':
                self._form = Form(attrs['action'])
                self.forms[attrs['id']] = self._form
        if tag == 'input' and self._form is not None and attrs.get('name'):
            if attrs.get('type') != 'checkbox' or 'checked' in attrs:
                self._form.fields.append((attrs['name'], attrs.get('value', '')))
        if tag == 'a' and 'href' in attrs:
            self.links.append(attrs['href'])
        if tag == 'li' and 'data-kind' in attrs:
            self.fragments.append((attrs['data-kind'], attrs['data-subject'], attrs['data-target'], attrs.get('data-line')))
        if 'data-state' in attrs:
            self.state = attrs['data-state']
        if 'data-pending' in attrs:
            self.pending = int(attrs['data-pending'])

    def handle_endtag(self, tag):
        if tag == 'form':
            self._form = None
