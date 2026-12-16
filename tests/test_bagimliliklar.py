import json

from repotara.bagimliliklar import Paket, osv_tara, paketleri_oku, sabitlenmemis
from repotara.modeller import Onem


def test_requirements():
    metin = "# not\nJinja2==2.4.1  # eski\nrequests[socks]==2.19.0 ; python_version>'3'\nflask>=2\n"
    paketler = paketleri_oku("requirements.txt", metin)
    assert [(p.ad, p.surum, p.satir) for p in paketler] == [
        ("Jinja2", "2.4.1", 2),
        ("requests", "2.19.0", 3),
    ]
    (b,) = sabitlenmemis("requirements.txt", metin)
    assert "flask" in b.aciklama and b.onem == Onem.DUSUK


def test_package_lock():
    veri = {
        "lockfileVersion": 3,
        "packages": {
            "": {"name": "x", "version": "1.0.0"},
            "node_modules/lodash": {"version": "4.17.0"},
            "node_modules/a/node_modules/@b/c": {"version": "1.2.3"},
            "node_modules/yerel": {"link": True},
        },
    }
    paketler = paketleri_oku("package-lock.json", json.dumps(veri))
    assert {(p.ad, p.surum, p.ekosistem) for p in paketler} == {
        ("lodash", "4.17.0", "npm"),
        ("@b/c", "1.2.3", "npm"),
    }


def test_uv_lock_kendi_projesini_atlar():
    metin = (
        '[[package]]\nname = "ben"\nversion = "0.1"\nsource = { editable = "." }\n'
        '[[package]]\nname = "jinja2"\nversion = "2.4.1"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
    )
    assert [p.ad for p in paketleri_oku("uv.lock", metin)] == ["jinja2"]


def _acik(kimlik, onem, *duzeltmeler, takma=()):
    return {
        "id": kimlik,
        "aliases": list(takma),
        "summary": "Aciklama",
        "database_specific": {"severity": onem},
        "affected": [
            {
                "package": {"name": "jinja2", "ecosystem": "PyPI"},
                "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": d}]}],
            }
            for d in duzeltmeler
        ],
    }


def test_osv_paket_basina_tek_bulgu():
    kayitlar = {
        "GHSA-1": _acik("GHSA-1", "MODERATE", "2.10.1"),
        "GHSA-2": _acik("GHSA-2", "HIGH", "2.11.3", "3.1.6"),
    }
    gidenler = []

    def istek(yol, govde=None):
        gidenler.append(govde)
        if yol == "/v1/querybatch":
            return {"results": [{"vulns": [{"id": k} for k in kayitlar]}]}
        return kayitlar[yol.rsplit("/", 1)[1]]

    (b,) = osv_tara([Paket("Jinja2", "2.4.1", "PyPI", "requirements.txt", 2)], istek)
    assert b.onem == Onem.YUKSEK
    assert "2.11.3" in b.cozum
    assert (b.dosya, b.satir) == ("requirements.txt", 2)
    assert gidenler[0] == {
        "queries": [{"package": {"name": "Jinja2", "ecosystem": "PyPI"}, "version": "2.4.1"}]
    }


def test_osv_sayfalama():
    def istek(yol, govde=None):
        if yol != "/v1/querybatch":
            return _acik(yol.rsplit("/", 1)[1], "LOW", "3.0")
        if "page_token" in govde["queries"][0]:
            return {"results": [{"vulns": [{"id": "B"}]}]}
        return {"results": [{"vulns": [{"id": "A"}], "next_page_token": "t"}]}

    (b,) = osv_tara([Paket("jinja2", "2", "PyPI", "r", 1)], istek)
    assert "A" in b.aciklama and "B" in b.aciklama


def test_zararli_paket_kritik():
    def istek(yol, govde=None):
        if yol == "/v1/querybatch":
            return {"results": [{"vulns": [{"id": "MAL-2024-1"}]}]}
        return {"id": "MAL-2024-1", "affected": []}

    (b,) = osv_tara([Paket("kotu", "1", "npm", "package-lock.json", 1)], istek)
    assert b.onem == Onem.KRITIK


def test_bilinmeyen_onem_ve_duzeltme_durustce_soylenir():
    def istek(yol, govde=None):
        if yol == "/v1/querybatch":
            return {"results": [{"vulns": [{"id": "PYSEC-1"}]}]}
        return {"id": "PYSEC-1", "affected": []}

    (b,) = osv_tara([Paket("a", "1", "PyPI", "r", 1)], istek)
    assert b.onem == Onem.ORTA
    assert "ORTA kabul edildi" in b.aciklama
    assert "OSV kaydında" in b.cozum
