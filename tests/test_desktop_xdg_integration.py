# Integration test: XDG compliance (Requirements 6.2, 6.3, 6.4, 6.8)
import logging
import os
from unittest.mock import patch

from linxpad.services.desktop import DesktopScanner
from linxpad.services.icons import IconResolver


def _write(root, fid, name, extra=""):
    path = os.path.join(root, f"{fid}.desktop")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"[Desktop Entry]\nType=Application\nName={name}\nExec={fid}\n{extra}")


def _scan(dirs):
    with patch("linxpad.services.desktop.application_dirs", return_value=dirs):
        return {r["id"] for r in DesktopScanner(IconResolver()).scan()}


def _populate(root):
    _write(root, "plain", "Plain")
    _write(root, "hidden", "Hidden", "Hidden=true\n")
    _write(root, "only-kde", "OnlyKde", "OnlyShowIn=KDE;\n")
    _write(root, "only-gnome", "OnlyGnome", "OnlyShowIn=GNOME;\n")
    _write(root, "not-kde", "NotKde", "NotShowIn=KDE;\n")
    _write(root, "tryexec-ok", "TryOk", "TryExec=sh\n")
    _write(root, "tryexec-missing", "TryMissing", "TryExec=linxpad-no-such-binary\n")


def test_xdg_fields_respected_for_kde(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    _populate(str(tmp_path))
    assert _scan([str(tmp_path)]) == {"plain", "only-kde", "tryexec-ok"}


def test_xdg_fields_respected_for_gnome(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    _populate(str(tmp_path))
    assert _scan([str(tmp_path)]) == {"plain", "only-gnome", "not-kde", "tryexec-ok"}


def test_colon_separated_desktop_list(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    _populate(str(tmp_path))
    assert "only-gnome" in _scan([str(tmp_path)])


def test_permission_error_logged_and_scan_continues(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    bad, good = tmp_path / "bad", tmp_path / "good"
    bad.mkdir()
    good.mkdir()
    _write(str(bad), "denied", "Denied")
    _write(str(good), "ok", "Ok")
    real_walk = os.walk

    def walk(d, *a, **kw):
        if d == str(bad):
            raise PermissionError("denied")
        return real_walk(d, *a, **kw)

    with patch("linxpad.services.desktop.os.walk", side_effect=walk):
        with caplog.at_level(logging.WARNING):
            ids = _scan([str(bad), str(good)])
    assert ids == {"ok"}
    assert str(bad) in caplog.text
