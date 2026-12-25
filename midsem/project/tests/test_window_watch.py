import os

from app import window_watch


def test_finds_cmd_ancestor():
    table = {10: (5, "python.exe"), 5: (3, "python.exe"), 3: (1, "cmd.exe"), 1: (0, "explorer.exe")}
    assert window_watch.find_window_process(10, table) == 3


def test_no_cmd_ancestor_returns_none():
    table = {10: (5, "python.exe"), 5: (1, "explorer.exe"), 1: (0, "x.exe")}
    assert window_watch.find_window_process(10, table) is None


def test_does_nothing_when_not_enabled(monkeypatch):
    monkeypatch.delenv("STOP_WITH_WINDOW", raising=False)
    assert window_watch.start_if_enabled() is None
