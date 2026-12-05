import os

from linxpad.services.desktop import DesktopScanner


def test_compute_file_id_nested():
    assert DesktopScanner._compute_file_id("/a/kde4/kate.desktop", "/a") == "kde4-kate"


def test_compute_file_id_flat():
    assert DesktopScanner._compute_file_id("/a/firefox.desktop", "/a") == "firefox"


def test_scan_dedups_by_file_id(tmp_path):
    hi, lo = tmp_path / "hi", tmp_path / "lo"
    for base in (hi, lo):
        (base / "kde4").mkdir(parents=True)
        (base / "kde4" / "kate.desktop").write_text(
            "[Desktop Entry]\nName=Kate\nExec=kate\nType=Application\n"
        )
    result = DesktopScanner()._scan_dirs([str(hi), str(lo)])
    assert len(result) == 1
