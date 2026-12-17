"""Taranacak dosyaları bulur ve güvenli biçimde okur."""

import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

ATLANAN_KLASORLER = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
    ".next", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
}  # fmt: skip
EN_BUYUK_BOYUT = 5_000_000
EN_UZUN_SATIR = 100_000


def _git_dosyalari(kok: Path) -> list[Path] | None:
    """Git'in bildiği ve yok saymadığı dosyalar; git reposu değilse None."""
    if not (kok / ".git").exists():
        return None
    # fsmonitor kapalı: taranan reponun ayarı bizim makinemizde komut çalıştıramasın.
    komut = [
        "git", "-c", "core.fsmonitor=false", "-C", str(kok),
        "ls-files", "-z", "--cached", "--others", "--exclude-standard",
    ]  # fmt: skip
    try:
        sonuc = subprocess.run(komut, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return [kok / os.fsdecode(ad) for ad in sonuc.stdout.split(b"\0") if ad]


def _klasor_dosyalari(kok: Path) -> list[Path]:
    bulunan = []
    for klasor, altlar, adlar in os.walk(kok):
        altlar[:] = [a for a in altlar if a not in ATLANAN_KLASORLER]
        bulunan += [Path(klasor, ad) for ad in adlar]
    return bulunan


def dosyalari_bul(kok: Path) -> list[Path]:
    """Sembolik bağlar hariç taranacak dosyalar, sıralı."""
    adaylar = _git_dosyalari(kok)
    if adaylar is None:
        adaylar = _klasor_dosyalari(kok)
    return sorted({d for d in adaylar if d.is_file() and not _bag_iceriyor(kok, d)})


def _bag_iceriyor(kok: Path, dosya: Path) -> bool:
    yol = kok
    for parca in dosya.relative_to(kok).parts:
        yol = yol / parca
        if yol.is_symlink():
            return True
    return False


def metin_oku(yol: Path) -> str | None:
    """Dosyanın metni; ikili dosyaysa None. Okunamazsa OSError yükseltir."""
    veri = yol.read_bytes()
    if b"\0" in veri[:8192]:
        return None
    return veri.decode("utf-8", errors="replace")


def satirlari_oku(yol: Path) -> Iterator[tuple[int, str]]:
    """Büyük dosyayı belleğe almadan (satır no, metin) verir; çok uzun satırları kısaltır."""
    with yol.open("rb") as dosya:
        if b"\0" in dosya.read(8192):
            return
        dosya.seek(0)
        no = 0
        while parca := dosya.readline(EN_UZUN_SATIR):
            no += 1
            yield no, parca.decode("utf-8", errors="replace").removesuffix("\n")
            while parca and not parca.endswith(b"\n"):  # satırın kalanını atla
                parca = dosya.readline(EN_UZUN_SATIR)
