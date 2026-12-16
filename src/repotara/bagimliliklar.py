"""Bağımlılıkları okur ve bilinen açıkları OSV.dev'e sorar."""

import json
import re
import tomllib
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import PurePosixPath

from .modeller import Bulgu, Onem

OSV = "https://api.osv.dev"
PARTI = 500
ONEMLER = {
    "LOW": Onem.DUSUK, "MODERATE": Onem.ORTA, "MEDIUM": Onem.ORTA,
    "HIGH": Onem.YUKSEK, "CRITICAL": Onem.KRITIK,
}  # fmt: skip
SABIT = re.compile(r"^([A-Za-z0-9][\w.-]*)\s*(?:\[[^\]]*\])?\s*={2,3}\s*([\w.!+-]+)(?!\S*\*)")
AD = re.compile(r"^([A-Za-z0-9][\w.-]*)")


@dataclass(frozen=True)
class Paket:
    ad: str
    surum: str
    ekosistem: str
    dosya: str
    satir: int


def _requirements_mi(ad: str) -> bool:
    return bool(re.fullmatch(r"requirements.*\.txt", PurePosixPath(ad).name))


def _gereksinimler(metin: str):
    for no, satir in enumerate(metin.split("\n"), 1):
        satir = re.sub(r"(^|\s)#.*", "", satir).split(";")[0].strip()
        if satir and not satir.startswith("-") and "://" not in satir:
            yield no, satir


def _satir_bul(metin: str, aranan: str) -> int:
    konum = metin.find(aranan)
    return metin.count("\n", 0, konum) + 1 if konum >= 0 else 1


def _npm_paketleri(veri: dict):
    """(ad, sürüm, satır bulmak için anahtar) üçlüleri; kilit sürümü 1, 2 ve 3."""
    if "packages" in veri:
        for yol, bilgi in veri["packages"].items():
            if "node_modules/" in yol and not bilgi.get("link") and bilgi.get("version"):
                ad = bilgi.get("name") or yol.rsplit("node_modules/", 1)[1]
                yield ad, bilgi["version"], yol
        return
    yigin = [veri.get("dependencies", {})]
    while yigin:
        for ad, bilgi in yigin.pop().items():
            if bilgi.get("version"):
                yield ad, bilgi["version"], ad
            yigin.append(bilgi.get("dependencies", {}))


def paketleri_oku(ad: str, metin: str) -> list[Paket]:
    """Tanınmayan dosyada boş liste; bozuk dosyada ValueError."""
    dosya = PurePosixPath(ad).name
    if _requirements_mi(ad):
        eslesmeler = [(no, SABIT.match(s)) for no, s in _gereksinimler(metin)]
        return [Paket(m[1], m[2], "PyPI", ad, no) for no, m in eslesmeler if m]
    try:
        if dosya == "package-lock.json":
            return [
                Paket(p, surum, "npm", ad, _satir_bul(metin, json.dumps(yol)))
                for p, surum, yol in _npm_paketleri(json.loads(metin))
            ]
        if dosya in ("uv.lock", "poetry.lock"):
            return [
                Paket(p["name"], p["version"], "PyPI", ad,
                      _satir_bul(metin, f'name = "{p["name"]}"\nversion = "{p["version"]}"'))
                for p in tomllib.loads(metin).get("package", [])
                if "version" in p and not {"editable", "virtual", "directory", "path"}
                & set(p.get("source", {}))
            ]  # fmt: skip
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError) as hata:
        raise ValueError("dosya biçimi okunamadı") from hata
    return []


def sabitlenmemis(ad: str, metin: str) -> list[Bulgu]:
    """Sürümü `==` ile sabitlenmemiş paketler için dosya başına tek bulgu."""
    if not _requirements_mi(ad):
        return []
    acik = [(no, AD.match(s)) for no, s in _gereksinimler(metin) if not SABIT.match(s)]
    acik = [(no, m[1]) for no, m in acik if m]
    if not acik:
        return []
    adlar = ", ".join(a for _, a in acik[:5]) + (" ve diğerleri" if len(acik) > 5 else "")
    return [
        Bulgu(
            "surum-sabit-degil",
            Onem.DUSUK,
            ad,
            acik[0][0],
            f"{len(acik)} paketin sürümü sabitlenmemiş",
            f"{adlar}: her kurulumda farklı sürüm gelebilir. Bu paketlerin açıkları kontrol "
            "edilemedi.",
            "Sürümleri `paket==1.2.3` biçiminde yaz veya `uv lock` ile kilit dosyası oluştur.",
        )  # fmt: skip
    ]


def osv_istek(yol: str, govde: dict | None = None) -> dict:
    veri = json.dumps(govde).encode() if govde is not None else None
    basliklar = {"Content-Type": "application/json", "User-Agent": "repotara"}
    istek = urllib.request.Request(OSV + yol, veri, basliklar)
    with urllib.request.urlopen(istek, timeout=30) as yanit:
        return json.load(yanit)


def _aciklari_sor(paketler: list[Paket], istek: Callable) -> dict[tuple, set[str]]:
    """Her (ad, sürüm, ekosistem) için açık kimlikleri; sonuç sayfalarını sonuna dek izler."""
    anahtarlar = list(dict.fromkeys((p.ad, p.surum, p.ekosistem) for p in paketler))
    sonuc: dict[tuple, set[str]] = {a: set() for a in anahtarlar}
    bekleyen = [
        (a, {"package": {"name": a[0], "ecosystem": a[2]}, "version": a[1]}) for a in anahtarlar
    ]
    while bekleyen:
        parti, bekleyen = bekleyen[:PARTI], bekleyen[PARTI:]
        yanit = istek("/v1/querybatch", {"queries": [s for _, s in parti]})
        for (anahtar, sorgu), r in zip(parti, yanit["results"], strict=True):
            sonuc[anahtar] |= {v["id"] for v in (r or {}).get("vulns", [])}
            if (r or {}).get("next_page_token"):
                bekleyen.append((anahtar, {**sorgu, "page_token": r["next_page_token"]}))
    return sonuc


def _surum(metin: str) -> tuple[int, ...]:
    """Kaba sıralama için sürümün baştaki sayıları."""
    m = re.match(r"v?(\d+(?:\.\d+)*)", metin)
    return tuple(int(x) for x in m[1].split(".")) if m else ()


def _duzeltme(acik: dict, paket: Paket) -> str | None:
    """Bu açığı kapatan, şu ankinden yeni en küçük sürüm."""

    def sade(ad: str) -> str:
        return re.sub(r"[-_.]+", "-", ad).lower()

    surumler = [
        olay["fixed"]
        for a in acik.get("affected", [])
        if sade(a.get("package", {}).get("name", "")) == sade(paket.ad)
        for aralik in a.get("ranges", [])
        if aralik.get("type") != "GIT"
        for olay in aralik.get("events", [])
        if "fixed" in olay and _surum(olay["fixed"]) > _surum(paket.surum)
    ]
    return min(surumler, key=_surum, default=None)


def _onem(acik: dict) -> Onem | None:
    if acik["id"].startswith("MAL-"):
        return Onem.KRITIK
    return ONEMLER.get(str(acik.get("database_specific", {}).get("severity", "")).upper())


def _paket_bulgusu(paket: Paket, aciklar: list[dict]) -> Bulgu:
    onemler = [o for o in map(_onem, aciklar) if o]
    onem = max(onemler, default=Onem.ORTA)
    onem_notu = "" if onemler else " Önem derecesi yayınlanmamış, ORTA kabul edildi."
    # Aynı açık birden çok veritabanında olabilir; takma adlarıyla teke indir.
    gorulen: set[str] = set()
    tekil = []
    for a in sorted(aciklar, key=lambda a: (-(_onem(a) or 0), a["id"])):
        adlar = {a["id"], *a.get("aliases", [])}
        if not adlar & gorulen:
            tekil.append(a)
        gorulen |= adlar

    if any(a["id"].startswith("MAL-") for a in tekil):
        cozum = "Paketi hemen kaldır; kurulu olduğu makinedeki anahtar ve parolaları yenile."
    else:
        duzeltmeler = [_duzeltme(a, paket) for a in tekil]
        bilinen = [d for d in duzeltmeler if d]
        cozum = (
            "OSV kaydında düzeltilmiş sürüm yazmıyor. Paketin duyurularını izle veya "
            "alternatifini değerlendir."
        )
        if bilinen:
            hedef = max(bilinen, key=_surum)
            cozum = f"En az {hedef} sürümüne yükselt ve testlerini çalıştır."
            if len(bilinen) < len(tekil):
                cozum += " Bazı açıklar için düzeltilmiş sürüm yazmıyor."
    ozet = tekil[0].get("summary") or "ayrıntı için kimliği osv.dev'de ara"
    kimlikler = ", ".join(a["id"] for a in tekil[:4])
    if len(tekil) > 4:
        kimlikler += f" ve {len(tekil) - 4} açık daha"
    return Bulgu(
        "acik-bagimlilik", onem, paket.dosya, paket.satir,
        f"{paket.ad} {paket.surum}: bilinen {len(tekil)} güvenlik açığı",
        f"En önemlisi: {ozet} ({kimlikler}).{onem_notu}", cozum,
    )  # fmt: skip


def osv_tara(paketler: list[Paket], istek: Callable = osv_istek) -> list[Bulgu]:
    """Ağ hatasını yutmaz; çağıran taraf taramanın eksik kaldığını bildirir."""
    sonuc = _aciklari_sor(paketler, istek)
    kimlikler = sorted(set().union(*sonuc.values()))
    with ThreadPoolExecutor(max_workers=8) as havuz:
        ayrinti = dict(
            zip(kimlikler, havuz.map(lambda k: istek(f"/v1/vulns/{k}"), kimlikler), strict=True)
        )
    bulgular = []
    for p in dict.fromkeys(paketler):
        aciklar = [ayrinti[k] for k in sonuc[(p.ad, p.surum, p.ekosistem)]]
        if aciklar:
            bulgular.append(_paket_bulgusu(p, aciklar))
    return bulgular
