import json
import subprocess
import tracemalloc

import pytest

from repotara import cli

AWS = "AKIA" + "Q7ZK2M9XW4RT6YPL"
DIGER = "AKIA" + "B3NV8C5HJ1DS7GQE"


class Repo:
    def __init__(self, kok):
        self.kok = kok
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.com")

    def git(self, *arg):
        return subprocess.run(
            ["git", "-C", str(self.kok), *arg], check=True, capture_output=True, text=True
        ).stdout.strip()

    def yaz(self, ad, icerik):
        yol = self.kok / ad
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_bytes(icerik if isinstance(icerik, bytes) else icerik.encode())
        return self.kaydet()

    def sil(self, ad):
        (self.kok / ad).unlink()
        return self.kaydet()

    def kaydet(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path)


def tara(repo, capsys, *ek):
    kod = cli.main([str(repo.kok), "--cevrimdisi", "--json", *ek])
    cikti = capsys.readouterr().out
    assert AWS not in cikti and DIGER not in cikti
    return kod, json.loads(cikti)


def test_silinen_anahtar_yalnizca_gecmis_ile_bulunur(repo, capsys):
    ilk = repo.yaz("a b/ayar.py", f"x = 1\nk = '{AWS}'\n")
    repo.yaz("a b/ayar.py", "x = 1\n")
    assert tara(repo, capsys)[0] == 0
    kod, veri = tara(repo, capsys, "--gecmis")
    (b,) = veri["bulgular"]
    assert kod == 1
    assert (b["dosya"], b["satir"], b["commit"]) == ("a b/ayar.py", 2, ilk[:10])
    assert b["onem"] == "KRİTİK" and "geçmiş" in b["baslik"].lower()


def test_hala_duran_anahtar_iki_kez_raporlanmaz(repo, capsys):
    repo.yaz("a.py", f"k = '{AWS}'\n")
    repo.yaz("a.py", f"\n\nk = '{AWS}'\n")
    (b,) = tara(repo, capsys, "--gecmis")[1]["bulgular"]
    assert b["commit"] == "" and b["satir"] == 3


def test_ayni_anahtar_ilk_eklendigi_yerle_bir_kez(repo, capsys):
    ilk = repo.yaz("a.py", f"k = '{AWS}'\n")
    repo.yaz("b.py", f"k = '{AWS}'\n")
    repo.sil("a.py")
    repo.sil("b.py")
    (b,) = tara(repo, capsys, "--gecmis")[1]["bulgular"]
    assert (b["dosya"], b["commit"]) == ("a.py", ilk[:10])


def test_baska_dal_ve_birlestirme_commiti(repo, capsys):
    repo.yaz("a.py", "x = 1\n")
    repo.git("switch", "-q", "-c", "yan")
    repo.yaz("yan.py", f"k = '{AWS}'\n")
    repo.sil("yan.py")
    repo.git("switch", "-q", "main")
    repo.yaz("c.py", "y = 1\n")
    repo.git("merge", "-q", "--no-commit", "--no-ff", "yan")
    repo.yaz("m.py", f"k = '{DIGER}'\n")
    repo.sil("m.py")
    adlar = {b["dosya"] for b in tara(repo, capsys, "--gecmis")[1]["bulgular"]}
    assert adlar == {"yan.py", "m.py"}


def test_silinen_env_ve_veritabani(repo, capsys):
    repo.yaz(".env", "DEBUG=1\n")
    repo.yaz("db.sqlite3", b"SQLite format 3\0\0\0")
    repo.sil(".env")
    repo.sil("db.sqlite3")
    kurallar = {b["kural"] for b in tara(repo, capsys, "--gecmis")[1]["bulgular"]}
    assert kurallar == {"env-dosyasi", "veritabani-dosyasi"}


def test_diff_gibi_gorunen_icerik_yaniltmaz(repo, capsys):
    repo.yaz("a.txt", f"++ b/sahte.py\n@@ -1 +1 @@\ndiff --git a/z b/z\nk = '{AWS}'\n")
    repo.sil("a.txt")
    (b,) = tara(repo, capsys, "--gecmis")[1]["bulgular"]
    assert (b["dosya"], b["satir"]) == ("a.txt", 4)


def test_yoksay_isaretli_deger_gecmiste_de_yoksayilir(repo, capsys):
    repo.yaz("a.py", f"k = '{AWS}'\n")
    repo.yaz("a.py", f"k = '{AWS}'  # tara: yoksay\n")
    assert tara(repo, capsys, "--gecmis") == (
        0,
        {"dosya_sayisi": 1, "uyarilar": [], "bulgular": []},
    )


def test_repo_ayari_komut_calistiramaz_ve_bicimi_bozamaz(repo, capsys):
    iz = repo.kok.parent / (repo.kok.name + "-iz")
    repo.yaz(".gitattributes", "*.py diff=kotu\n")
    repo.yaz("a.py", f"k = '{AWS}'\n")
    repo.sil("a.py")
    betik = repo.kok / ".git" / "kotu.sh"
    betik.write_text(f"#!/bin/sh\ntouch '{iz}'\n")
    betik.chmod(0o755)
    repo.git("config", "diff.external", str(betik))
    repo.git("config", "diff.kotu.textconv", str(betik))
    repo.git("config", "diff.noprefix", "true")
    repo.git("config", "color.ui", "always")
    (b,) = tara(repo, capsys, "--gecmis")[1]["bulgular"]
    assert b["dosya"] == "a.py"
    assert not iz.exists()


def test_git_olmayan_klasor_ve_sig_klon_eksik_sayilir(tmp_path, capsys):
    duz = tmp_path / "duz"
    duz.mkdir()
    assert cli.main([str(duz), "--cevrimdisi", "--gecmis"]) == 2
    assert "geçmiş" in capsys.readouterr().out.lower()
    (tmp_path / "asil").mkdir()
    asil = Repo(tmp_path / "asil")
    asil.yaz("a", "1")
    asil.yaz("a", "2")
    sig = tmp_path / "sig"
    subprocess.run(
        ["git", "clone", "-q", "--depth=1", f"file://{asil.kok}", str(sig)],
        check=True,
        capture_output=True,
    )
    assert cli.main([str(sig), "--cevrimdisi", "--gecmis"]) == 2


def test_commitsiz_repo(repo, capsys):
    assert tara(repo, capsys, "--gecmis")[0] == 0


def test_metin_raporunda_commit_ve_ipucu(repo, capsys):
    ilk = repo.yaz("a.py", f"k = '{AWS}'\n")
    repo.sil("a.py")
    cli.main([str(repo.kok), "--cevrimdisi", "--gecmis"])
    assert f"a.py:1 (commit {ilk[:10]}" in capsys.readouterr().out
    cli.main([str(repo.kok), "--cevrimdisi"])
    assert "--gecmis" in capsys.readouterr().out


def _ozel_anahtar(govde):
    tur = "OPENSSH PRIVATE KEY"
    return f"-----BEGIN {tur}-----\nortakbaslangic\n{govde}\n-----END {tur}-----\n"


def test_ayni_dosyada_degistirilen_ozel_anahtar_bulunur(repo, capsys):
    ilk = repo.yaz("id_x", _ozel_anahtar("eskigovde"))
    repo.yaz("id_x", _ozel_anahtar("yenigovde"))
    bulgular = tara(repo, capsys, "--gecmis")[1]["bulgular"]
    assert sorted(b["commit"] for b in bulgular) == ["", ilk[:10]]
    assert "govde" not in json.dumps(bulgular)


def test_duran_ozel_anahtar_tekrarlanmaz(repo, capsys):
    repo.yaz("id_x", _ozel_anahtar("govde"))
    repo.git("mv", "id_x", "yeni_ad")
    repo.kaydet()
    (b,) = tara(repo, capsys, "--gecmis")[1]["bulgular"]
    assert (b["dosya"], b["commit"]) == ("yeni_ad", "")


def test_buyuk_dosyada_duran_sir_silinmis_sayilmaz(repo, capsys, monkeypatch):
    repo.yaz("a.py", f"k = '{AWS}'\n")
    monkeypatch.setattr(cli, "EN_BUYUK_BOYUT", 5)
    kod, veri = tara(repo, capsys, "--gecmis")
    assert kod == 2 and veri["bulgular"] == [] and veri["uyarilar"]


def test_ozel_karakterli_dosya_adi(repo, capsys):
    repo.yaz("a\tb ğ.sqlite3", b"x\0")
    (b,) = tara(repo, capsys, "--gecmis")[1]["bulgular"]
    assert b["commit"] == "" and b["dosya"] == "a\tb ğ.sqlite3"


def test_tek_committe_cok_dosya_dogru_yere_baglanir(repo, capsys):
    (repo.kok / "a.py").write_text("x = 1\n")
    repo.yaz("b.py", f"y = 1\nk = '{AWS}'\n")
    repo.sil("b.py")
    (b,) = tara(repo, capsys, "--gecmis")[1]["bulgular"]
    assert (b["dosya"], b["satir"]) == ("b.py", 2)


def test_utf8_olmayan_satirdaki_sir(repo, capsys):
    satir = b"k = '" + AWS.encode() + b"'  # \xfe\xe7\n"
    repo.yaz("a.py", satir)
    assert len(tara(repo, capsys, "--gecmis")[1]["bulgular"]) == 1
    repo.sil("a.py")
    assert len(tara(repo, capsys, "--gecmis")[1]["bulgular"]) == 1


def test_gecmis_klonuna_daha_uzun_sure(monkeypatch):
    from repotara import kaynak

    sureler = []
    monkeypatch.setattr(kaynak.subprocess, "run", lambda *a, **k: sureler.append(k["timeout"]))
    for gecmis in (False, True):
        with kaynak.hazirla("ali/proje", gecmis):
            pass
    assert sureler == [300, 1800]


def test_tek_satirlik_ozel_anahtar_komsu_satirdan_etkilenmez(repo, capsys):
    tur = "PRIVATE KEY"
    satir = f'"k": "-----BEGIN {tur}-----\\ngovde\\n-----END {tur}-----\\n",\n'
    repo.yaz("a.json", satir + '"x": 1\n')
    repo.yaz("a.json", satir + '"x": 2\n')
    (b,) = tara(repo, capsys, "--gecmis")[1]["bulgular"]
    assert b["commit"] == ""


def test_cok_buyuk_dosya_bellege_alinmaz(repo, capsys):
    repo.yaz("a.py", f"k = '{AWS}'\n")
    repo.sil("a.py")
    with (repo.kok / "veri.txt").open("wb") as f:
        f.write(b"x" * 40_000_000 + b"\n" + f"k = '{AWS}'\n".encode())
    tracemalloc.start()
    try:
        kod, veri = tara(repo, capsys, "--gecmis")
        en_yuksek = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert kod == 2 and veri["bulgular"] == []  # sır hâlâ duruyor, "silinmiş" denmez
    assert en_yuksek < 10_000_000


def test_uzun_dosyada_ozel_anahtar_kimligi_korunur(repo, capsys, monkeypatch):
    repo.yaz("a.txt", "satir\n" * 450 + _ozel_anahtar("govde") + "satir\n" * 450)
    monkeypatch.setattr(cli, "EN_BUYUK_BOYUT", 5)
    assert tara(repo, capsys, "--gecmis")[1]["bulgular"] == []
