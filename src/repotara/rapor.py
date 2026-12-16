"""Bulguları Türkçe metin veya JSON olarak yazar."""

import json
import textwrap
import unicodedata

from .modeller import Bulgu, Onem

RENKLER = {Onem.KRITIK: "1;31", Onem.YUKSEK: "31", Onem.ORTA: "33", Onem.DUSUK: "36"}


def temizle(metin: str) -> str:
    """Taranan repodan gelen metnin terminali yönetmesini engeller."""
    return "".join("?" if unicodedata.category(c) in ("Cc", "Cf", "Cs") else c for c in metin)


def sirala(bulgular: list[Bulgu]) -> list[Bulgu]:
    return sorted(bulgular, key=lambda b: (-b.onem, b.dosya, b.satir, b.kural))


def metin_rapor(bulgular: list[Bulgu], uyarilar: list[str], dosya_sayisi: int, renkli: bool) -> str:
    satirlar = [f"{dosya_sayisi} dosya tarandı.", ""]
    for b in sirala(bulgular):
        etiket = f"[{b.onem.etiket}]"
        if renkli:
            etiket = f"\x1b[{RENKLER[b.onem]}m{etiket}\x1b[0m"
        yer = f"{temizle(b.dosya)}:{b.satir}"
        if b.commit:
            yer += f" (commit {b.commit}, {b.tarih})"
        satirlar += [f"{etiket} {temizle(b.baslik)}", f"  Yer:   {yer}"]
        for ad, deger in (("Neden: ", b.aciklama), ("Çözüm: ", b.cozum)):
            satirlar += textwrap.wrap(
                temizle(deger), 96, initial_indent=f"  {ad}", subsequent_indent=" " * 9,
                break_long_words=False, break_on_hyphens=False,
            )  # fmt: skip
        satirlar.append("")
    satirlar += [f"UYARI: {temizle(u)}" for u in uyarilar]
    if bulgular:
        sayilar = [(o, sum(b.onem == o for b in bulgular)) for o in reversed(Onem)]
        dokum = ", ".join(f"{n} {o.etiket}" for o, n in sayilar if n)
        satirlar.append(f"Toplam {len(bulgular)} bulgu: {dokum}")
    elif uyarilar:
        satirlar.append("Yapılabilen kontrollerde sorun çıkmadı, ama tarama eksik.")
    else:
        satirlar.append("Bulgu yok. Bu, reponun tamamen güvenli olduğu anlamına gelmez.")
    return "\n".join(satirlar)


def json_rapor(bulgular: list[Bulgu], uyarilar: list[str], dosya_sayisi: int) -> str:
    kayitlar = [{**vars(b), "onem": b.onem.etiket} for b in sirala(bulgular)]
    veri = {"dosya_sayisi": dosya_sayisi, "uyarilar": uyarilar, "bulgular": kayitlar}
    return json.dumps(veri, ensure_ascii=False, indent=2)
