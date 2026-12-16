import json
import subprocess

import pytest

from repotara import cli
from repotara.kaynak import HedefHatasi, hedefi_coz
from repotara.rapor import temizle

AWS = "AKIA" + "Q7ZK2M9XW4RT6YPL"


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    subprocess.run(["git", "init", "-q", str(r)], check=True)
    return r


def test_temiz_repo(repo, capsys):
    (repo / "a.py").write_text("print('selam')\n")
    assert cli.main([str(repo), "--cevrimdisi"]) == 0
    assert "Bulgu yok" in capsys.readouterr().out


def test_bulgu_metin_ve_json_maskeli(repo, capsys):
    (repo / "a.py").write_text(f"k = '{AWS}'\n")
    assert cli.main([str(repo), "--cevrimdisi"]) == 1
    cikti = capsys.readouterr().out
    assert "a.py:1" in cikti and "Çözüm" in cikti and AWS not in cikti
    assert cli.main([str(repo), "--cevrimdisi", "--json"]) == 1
    cikti = capsys.readouterr().out
    assert AWS not in cikti
    assert json.loads(cikti)["bulgular"][0]["onem"] == "KRİTİK"


def test_gitignore_icindeki_env_raporlanmaz(repo):
    (repo / ".gitignore").write_text(".env\n")
    (repo / ".env").write_text(f"K={AWS}\n")
    assert cli.main([str(repo), "--cevrimdisi"]) == 0


def test_sembolik_bag_izlenmez(repo, tmp_path):
    (tmp_path / "disarida.txt").write_text(AWS)
    (repo / "bag.txt").symlink_to(tmp_path / "disarida.txt")
    (tmp_path / "dis").mkdir()
    (tmp_path / "dis" / "x.txt").write_text(AWS)
    (repo / "bagdizin").symlink_to(tmp_path / "dis")
    assert cli.main([str(repo), "--cevrimdisi"]) == 0


def test_git_olmayan_klasor(tmp_path):
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "a.js").write_text(AWS)
    assert cli.main([str(tmp_path), "--cevrimdisi"]) == 0
    (tmp_path / "a.js").write_text(AWS)
    assert cli.main([str(tmp_path), "--cevrimdisi"]) == 1


def test_osv_hatasi_temiz_sayilmaz(repo, monkeypatch, capsys):
    (repo / "requirements.txt").write_text("jinja2==3.1.6\n")

    def patla(*a, **k):
        raise OSError("ağ yok")

    monkeypatch.setattr(cli, "osv_istek", patla)
    assert cli.main([str(repo)]) == 2
    cikti = capsys.readouterr()
    assert "yapılamadı" in cikti.out + cikti.err
    assert "Bulgu yok" not in cikti.out


def test_bozuk_kilit_dosyasi(repo, capsys):
    (repo / "package-lock.json").write_text("{bozuk")
    assert cli.main([str(repo), "--cevrimdisi"]) == 2
    assert "package-lock.json" in capsys.readouterr().out


def test_olmayan_hedef(capsys):
    assert cli.main(["/yok/boyle/yer"]) == 2


def test_hedef_cozme():
    assert hedefi_coz("ali/proje") == "https://github.com/ali/proje.git"
    assert hedefi_coz("https://github.com/ali/proje/") == "https://github.com/ali/proje.git"
    for kotu in ["--upload-pack=x", "ext::sh -c x", "https://kotu.com/a/b", "a/b/c"]:
        with pytest.raises(HedefHatasi):
            hedefi_coz(kotu)


def test_kontrol_karakterleri_temizlenir():
    assert "\x1b" not in temizle("a\x1b[31mb\n")


def test_veritabani_dosyasi(repo, capsys):
    (repo / "db.sqlite3").write_bytes(b"SQLite format 3\0" + b"\0" * 50)
    assert cli.main([str(repo), "--cevrimdisi"]) == 1
    assert "db.sqlite3" in capsys.readouterr().out
