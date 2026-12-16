"""Hedefi yerel bir klasöre dönüştürür; GitHub repolarını geçici olarak indirir."""

import os
import re
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

GITHUB = re.compile(r"(?:https://github\.com/)?([A-Za-z0-9][\w-]*/[\w.-]+?)(?:\.git)?/?")


class HedefHatasi(Exception):
    pass


def hedefi_coz(hedef: str) -> str:
    """Yalnızca GitHub reposu kabul eder; git seçeneği veya başka protokol geçemez."""
    m = GITHUB.fullmatch(hedef)
    if not m:
        raise HedefHatasi(f"Klasör bulunamadı, GitHub reposu da değil: {hedef}")
    return f"https://github.com/{m[1]}.git"


@contextmanager
def hazirla(hedef: str, tam_gecmis: bool = False) -> Iterator[Path]:
    if Path(hedef).is_dir():
        yield Path(hedef).resolve()
        return
    adres = hedefi_coz(hedef)
    with tempfile.TemporaryDirectory(prefix="repotara-") as gecici:
        yer = Path(gecici).resolve() / "repo"
        komut = [
            "git", "-c", "core.symlinks=false", "clone", "--quiet",
            *([] if tam_gecmis else ["--depth=1"]), "--", adres, str(yer),
        ]  # fmt: skip
        ortam = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
        dakika = 30 if tam_gecmis else 5
        try:
            subprocess.run(
                komut, check=True, capture_output=True, text=True, timeout=dakika * 60, env=ortam
            )
        except FileNotFoundError as hata:
            raise HedefHatasi("git kurulu değil.") from hata
        except subprocess.TimeoutExpired as hata:
            raise HedefHatasi(f"Repo {dakika} dakikada indirilemedi.") from hata
        except subprocess.CalledProcessError as hata:
            raise HedefHatasi(f"Repo indirilemedi: {hata.stderr.strip()}") from hata
        yield yer
