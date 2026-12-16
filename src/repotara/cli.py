"""`tara` komutu."""

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .anahtarlar import anahtar_tara, dosya_adi_tara
from .bagimliliklar import Paket, osv_istek, osv_tara, paketleri_oku, sabitlenmemis
from .docker import compose_mi, compose_tara, dockerfile_mi, dockerfile_tara
from .dosyalar import EN_BUYUK_BOYUT, dosyalari_bul, metin_oku
from .kaynak import HedefHatasi, hazirla
from .modeller import Bulgu, Onem
from .rapor import json_rapor, metin_rapor, temizle


def tara(kok: Path, cevrimdisi: bool) -> tuple[list[Bulgu], list[str], int]:
    """(bulgular, uyarılar, dosya sayısı). Uyarı varsa tarama eksiktir."""
    dosyalar = dosyalari_bul(kok)
    bulgular: list[Bulgu] = []
    uyarilar: list[str] = []
    paketler: list[Paket] = []
    for yol in dosyalar:
        ad = yol.relative_to(kok).as_posix()
        bulgular += dosya_adi_tara(ad)
        try:
            if yol.stat().st_size > EN_BUYUK_BOYUT:
                uyarilar.append(f"{ad}: 5 MB'tan büyük, taranmadı.")
                continue
            metin = metin_oku(yol)
        except OSError:
            uyarilar.append(f"{ad}: okunamadı.")
            continue
        if metin is None:
            continue
        bulgular += anahtar_tara(ad, metin)
        bulgular += sabitlenmemis(ad, metin)
        if dockerfile_mi(ad):
            ignore = (kok / ".dockerignore").exists() or (yol.parent / ".dockerignore").exists()
            bulgular += dockerfile_tara(ad, metin, ignore)
        elif compose_mi(ad):
            bulgular += compose_tara(ad, metin)
        try:
            paketler += paketleri_oku(ad, metin)
        except ValueError as hata:
            uyarilar.append(f"{ad}: {hata}, bağımlılıkları kontrol edilmedi.")
    if paketler and not cevrimdisi:
        try:
            bulgular += osv_tara(paketler, osv_istek)
        except (OSError, ValueError, KeyError) as hata:
            uyarilar.append(f"Bağımlılık açığı kontrolü yapılamadı (OSV.dev): {hata}")
    return bulgular, uyarilar, len(dosyalar)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="tara", description="Repodaki güvenlik sorunlarını bulur ve Türkçe açıklar."
    )
    ap.add_argument("hedef", help="klasör, sahip/repo veya GitHub adresi")
    ap.add_argument("--json", action="store_true", help="sonucu JSON olarak yaz")
    ap.add_argument(
        "--cevrimdisi", action="store_true",
        help="bağımlılık açıklarını sorma (paket adları OSV.dev'e gitmez)",
    )  # fmt: skip
    ap.add_argument("--version", action="version", version=f"repotara {__version__}")
    secenek = ap.parse_args(argv)

    try:
        with hazirla(secenek.hedef) as kok:
            bulgular, uyarilar, sayi = tara(kok, secenek.cevrimdisi)
    except HedefHatasi as hata:
        print(f"HATA: {temizle(str(hata))}", file=sys.stderr)
        return 2

    if secenek.json:
        print(json_rapor(bulgular, uyarilar, sayi))
    else:
        renkli = sys.stdout.isatty() and "NO_COLOR" not in os.environ
        print(metin_rapor(bulgular, uyarilar, sayi, renkli))
        if secenek.cevrimdisi:
            print("Not: Çevrimdışı mod, bağımlılık açıkları kontrol edilmedi.")
    if any(b.onem >= Onem.YUKSEK for b in bulgular):
        return 1
    return 2 if uyarilar else 0


if __name__ == "__main__":
    sys.exit(main())
