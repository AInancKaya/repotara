"""`tara` komutu."""

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .anahtarlar import anahtar_tara, dosya_adi_tara, mevcut_degerler
from .bagimliliklar import Paket, osv_istek, osv_tara, paketleri_oku, sabitlenmemis
from .docker import compose_mi, compose_tara, dockerfile_mi, dockerfile_tara
from .dosyalar import EN_BUYUK_BOYUT, dosyalari_bul, metin_oku, satirlari_oku
from .gecmis import GecmisHatasi, gecmis_tara
from .kaynak import HedefHatasi, hazirla
from .modeller import Bulgu, Onem
from .rapor import json_rapor, metin_rapor, temizle


def tara(kok: Path, cevrimdisi: bool, gecmis: bool = False) -> tuple[list[Bulgu], list[str], int]:
    """(bulgular, uyarılar, dosya sayısı). Uyarı varsa tarama eksiktir."""
    dosyalar = dosyalari_bul(kok)
    bulgular: list[Bulgu] = []
    uyarilar: list[str] = []
    paketler: list[Paket] = []
    degerler: set[str] = set()
    for yol in dosyalar:
        ad = yol.relative_to(kok).as_posix()
        bulgular += dosya_adi_tara(ad)
        try:
            if yol.stat().st_size > EN_BUYUK_BOYUT:
                uyarilar.append(f"{ad}: 5 MB'tan büyük, taranmadı.")
                if gecmis:  # içinde duran sırlar geçmişte "silinmiş" görünmesin
                    degerler |= mevcut_degerler(ad, satirlari_oku(yol))
                continue
            metin = metin_oku(yol)
        except OSError:
            uyarilar.append(f"{ad}: okunamadı.")
            continue
        if metin is None:
            continue
        bulgular += anahtar_tara(ad, metin)
        if gecmis:
            degerler |= mevcut_degerler(ad, enumerate(metin.split("\n"), 1))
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
    if gecmis:
        adlar = {d.relative_to(kok).as_posix() for d in dosyalar}
        try:
            eski, eksikler = gecmis_tara(kok, adlar, degerler)
            bulgular += eski
            uyarilar += eksikler
        except GecmisHatasi as hata:
            uyarilar.append(f"Git geçmişi taranamadı: {hata}.")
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
    ap.add_argument(
        "--gecmis", action="store_true",
        help="silinmiş ama git geçmişinde kalmış sırları da ara (daha yavaş)",
    )  # fmt: skip
    ap.add_argument("--version", action="version", version=f"repotara {__version__}")
    secenek = ap.parse_args(argv)

    try:
        with hazirla(secenek.hedef, secenek.gecmis) as kok:
            bulgular, uyarilar, sayi = tara(kok, secenek.cevrimdisi, secenek.gecmis)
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
        if not secenek.gecmis:
            print("Not: Git geçmişi taranmadı. Silinmiş anahtarlar için --gecmis ekle.")
    if any(b.onem >= Onem.YUKSEK for b in bulgular):
        return 1
    return 2 if uyarilar else 0


if __name__ == "__main__":
    sys.exit(main())
