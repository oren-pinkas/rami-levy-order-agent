from rami_levy import cli


def test_render_formats_items_and_pending(capsys):
    cli.render([{"id": 1, "name": "milk", "quantity": 2, "price": 10}],
               [{"id": 164854, "name": "מחיר משלוח", "price": 35.9}],
               [{"phrase": "eggs", "candidates": [{"id": 9, "name": "eggs"}]}])
    out = capsys.readouterr().out
    assert "milk" in out and "מחיר משלוח" in out and "eggs" in out


def test_read_list_from_arg():
    assert cli.read_list(["rami-levy", "milk", "eggs"]) == "milk eggs"


def test_read_list_from_stdin(monkeypatch):
    monkeypatch.setattr("sys.stdin", _Stdin("bread\n"))
    assert cli.read_list([]) == "bread\n"


class _Stdin:
    def __init__(self, s):
        self.s = s

    def read(self):
        return self.s
