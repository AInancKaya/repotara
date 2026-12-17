"""Git geçmişinde kalmış, şu anki dosyalarda artık olmayan sırları bulur."""

import os
import re
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import replace
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

from .anahtarlar import dosya_adi_tara, env_dosyasi_tara, sirlari_bul
from .modeller import Bulgu

PARCA = re.compile(rb"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
# Git özel karakterli dosya adlarını C biçiminde yazar: "a\\tb", "a\\033b"
KACIS = re.compile(rb"\\([0-7]{3}|.)")
KACIS_HARFLERI = dict(zip(b"abtnvfr", b"\a\b\t\n\v\f\r", strict=True))
KACIS_HARFLERI = {bytes([k]): bytes([v]) for k, v in KACIS_HARFLERI.items()}
TEMIZLIK = " Geçmişten de çıkarmak için `git filter-repo` kullan."


class GecmisHatasi(Exception):
    """Geçmiş hiç taranamadı veya yarıda kaldı."""


class Ekleme(NamedTuple):
    commit: str
    tarih: str
    dosya: str
    satir: int  # 0: dosyanın kendisi; içerik satırı değil
    metin: str


def _git(kok: Path, *arguman: str) -> list[str]:
    # Taranan reponun ayarları komut çalıştıramasın diye fsmonitor kapalı.
    return ["git", "-c", "core.fsmonitor=false", "-c", "core.quotePath=false", "-C", str(kok),
            *arguman]  # fmt: skip


def _gunluk_komutu(kok: Path) -> list[str]:
    """En eskiden yeniye bütün dalların farkları; kullanıcı ayarlarından bağımsız biçimde."""
    return _git(
        kok, "log", "--all", "--topo-order", "--reverse", "--format=%x00%H %cs",
        "--no-show-signature", "--patch", "--unified=0", "--diff-merges=first-parent",
        "--no-renames", "--no-ext-diff", "--no-textconv", "--no-color",
        "--src-prefix=a/", "--dst-prefix=b/", "--submodule=short",
    )  # fmt: skip


def _kacisi_coz(m: re.Match[bytes]) -> bytes:
    kod = m[1]
    return bytes([int(kod, 8)]) if len(kod) == 3 else KACIS_HARFLERI.get(kod, kod)


def _dosya_adi(baslik: bytes) -> str:
    """`a/AD b/AD` başlığından ad. Yeniden adlandırma kapalı olduğu için iki yarı eşittir."""
    ham = baslik[len(baslik) // 2 + 1 :]
    if ham.startswith(b'"'):
        ham = KACIS.sub(_kacisi_coz, ham[1:-1])
    ad = os.fsdecode(ham)
    return ad.removeprefix("b/")


def eklemeleri_ayikla(satirlar: Iterable[bytes]) -> Iterator[Ekleme]:
    """`git log -p` çıktısındaki dosyalar ve eklenen satırlar.

    Parça başlığındaki satır sayıları izlenir; böylece başlığa benzeyen içerik
    (örneğin `++ b/x`) ayrıştırıcıyı yanıltamaz.
    """
    commit = tarih = dosya = ""
    eksi = arti = no = 0
    for satir in satirlar:
        satir = satir.removesuffix(b"\n")
        if eksi or arti:
            if satir.startswith(b"+"):
                yield Ekleme(commit, tarih, dosya, no, satir[1:].decode("utf-8", "replace"))
                arti -= 1
                no += 1
            elif satir.startswith(b"-"):
                eksi -= 1
        elif satir.startswith(b"\0"):
            commit, _, tarih = satir[1:].decode().partition(" ")
        elif satir.startswith(b"diff --git "):
            dosya = _dosya_adi(satir.removeprefix(b"diff --git "))
            yield Ekleme(commit, tarih, dosya, 0, "")
        elif m := PARCA.match(satir):
            eksi, no, arti = int(m[1] or 1), int(m[2]), int(m[3] or 1)


def _gecmis_bulgusu(bulgu: Bulgu, e: Ekleme) -> Bulgu:
    return replace(
        bulgu,
        baslik=f"Git geçmişinde: {bulgu.baslik}",
        aciklama="Taranan güncel dosyalarda yok, ama repoyu indiren eski commit'te görebilir.",
        cozum=bulgu.cozum + TEMIZLIK,
        commit=e.commit[:10],
        tarih=e.tarih,
    )


def _sig_mi(kok: Path) -> bool:
    sonuc = subprocess.run(
        _git(kok, "rev-parse", "--is-shallow-repository"), capture_output=True, text=True
    )
    return sonuc.stdout.strip() == "true"


def gecmis_tara(kok: Path, adlar: set[str], degerler: set[str]) -> tuple[list[Bulgu], list[str]]:
    """(bulgular, uyarılar). `adlar` ve `degerler` şu an var olanlardır, tekrar raporlanmaz."""
    if not (kok / ".git").exists():
        raise GecmisHatasi("klasör bir git reposunun kökü değil")
    bulgular: list[Bulgu] = []
    uyarilar: list[str] = []
    gorulen_adlar, gorulen_degerler = set(adlar), set(degerler)
    try:
        if _sig_mi(kok):
            uyarilar.append("Repo sığ klonlanmış (shallow), geçmişin tamamı taranamadı.")
        with subprocess.Popen(
            _gunluk_komutu(kok), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        ) as surec:
            eklemeler = eklemeleri_ayikla(surec.stdout)
            for _, grup in groupby(eklemeler, key=lambda e: (e.commit, e.dosya)):
                e = next(grup)  # her dosya, satır numarası 0 olan bir kayıtla başlar
                if e.dosya not in gorulen_adlar:
                    gorulen_adlar.add(e.dosya)
                    for b in dosya_adi_tara(e.dosya) + env_dosyasi_tara(e.dosya):
                        bulgular.append(_gecmis_bulgusu(b, e))
                for b, deger in sirlari_bul(e.dosya, ((x.satir, x.metin) for x in grup)):
                    if deger not in gorulen_degerler:
                        gorulen_degerler.add(deger)
                        bulgular.append(_gecmis_bulgusu(b, e))
    except OSError as hata:
        raise GecmisHatasi(str(hata)) from hata
    if surec.returncode:
        uyarilar.append("git log hata verdi, geçmiş taraması yarıda kalmış olabilir.")
    return bulgular, uyarilar
