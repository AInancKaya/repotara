"""Bütün kontrollerin paylaştığı veri tipleri."""

from dataclasses import dataclass
from enum import IntEnum


class Onem(IntEnum):
    DUSUK = 1
    ORTA = 2
    YUKSEK = 3
    KRITIK = 4

    @property
    def etiket(self) -> str:
        return {1: "DÜŞÜK", 2: "ORTA", 3: "YÜKSEK", 4: "KRİTİK"}[self.value]


@dataclass(frozen=True)
class Bulgu:
    """Tek bir sorun. Metin alanlarına maskelenmemiş anahtar konmaz."""

    kural: str
    onem: Onem
    dosya: str
    satir: int
    baslik: str
    aciklama: str
    cozum: str
    commit: str = ""  # yalnızca git geçmişinden gelen bulgularda dolu
    tarih: str = ""
