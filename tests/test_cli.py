import numpy as np

from dho804 import __main__ as cli
from dho804 import Scope
from fakes import FakeTransport


def test_idn(monkeypatch, capsys):
    t = FakeTransport(lambda c: "RIGOL")
    monkeypatch.setattr(cli, "open_scope", lambda args: Scope(t, sleep=lambda s: None))
    assert cli.main(["idn"]) == 0
    assert capsys.readouterr().out.strip() == "RIGOL"


def test_png(monkeypatch, tmp_path):
    t = FakeTransport(lambda c: b"\x89PNG")
    monkeypatch.setattr(cli, "open_scope", lambda args: Scope(t, sleep=lambda s: None))
    out = tmp_path / "a.png"
    cli.main(["png", "-o", str(out)])
    assert out.read_bytes() == b"\x89PNG"
