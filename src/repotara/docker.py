"""Dockerfile ve compose dosyalarındaki riskli ayarları bulur."""

import re
from pathlib import PurePosixPath

from .modeller import Bulgu, Onem

SIR_ATAMASI = re.compile(
    r"\b\w*(?:password|passwd|secret|token|api_?key)\w*(?:=|\s+)[\"']?([^\s\"'$]{4,})", re.I
)


def dockerfile_mi(ad: str) -> bool:
    dosya = PurePosixPath(ad).name.lower()
    return dosya == "dockerfile" or dosya.startswith("dockerfile.") or dosya.endswith(".dockerfile")


def compose_mi(ad: str) -> bool:
    return bool(re.fullmatch(r"(?:docker-)?compose.*\.ya?ml", PurePosixPath(ad).name.lower()))


def _komutlar(metin: str):
    """Ters bölüyle bölünmüş satırları birleştirir; (satır no, komut, gerisi) verir."""
    baslangic, parca = 0, ""
    for no, satir in enumerate(metin.split("\n"), 1):
        satir = satir.strip()
        if not satir or satir.startswith("#"):
            continue
        baslangic = baslangic or no
        parca += satir.removesuffix("\\") + " "
        if not satir.endswith("\\"):
            komut, _, gerisi = parca.strip().partition(" ")
            yield baslangic, komut.upper(), gerisi.strip()
            baslangic, parca = 0, ""


def dockerfile_tara(ad: str, metin: str, dockerignore_var: bool) -> list[Bulgu]:
    bulgular = []

    def ekle(kural, onem, no, baslik, aciklama, cozum):
        bulgular.append(Bulgu(kural, onem, ad, no, baslik, aciklama, cozum))

    asamalar: dict[str, str] = {}  # aşama adı -> o aşamanın son kullanıcısı
    asama, kullanici, kullanici_satiri = "", "", 0
    for no, komut, gerisi in _komutlar(metin):
        if komut == "FROM":
            kelimeler = [k for k in gerisi.split() if not k.startswith("--")]
            if not kelimeler:
                continue
            imaj = kelimeler[0]
            onceki = asamalar.get(imaj.lower())
            kullanici, kullanici_satiri = onceki or "", no
            asama = kelimeler[2].lower() if len(kelimeler) > 2 else str(len(asamalar))
            asamalar[asama] = kullanici
            etiket = imaj.rsplit("/", 1)[-1].partition(":")[2]
            sabit = onceki is not None or imaj == "scratch" or "@" in imaj or "$" in imaj
            if not sabit and etiket in ("", "latest"):
                ekle(
                    "docker-latest", Onem.DUSUK, no, f"İmaj sürümü sabit değil: {imaj}",
                    "Bugün çalışan imaj yarın habersizce değişebilir.",
                    "Belirli bir etiket yaz, örneğin `python:3.12-slim`.",
                )  # fmt: skip
        elif komut == "USER":
            kullanici, kullanici_satiri = gerisi, no
            asamalar[asama] = gerisi
        elif komut in ("ENV", "ARG"):
            if SIR_ATAMASI.search(gerisi):
                ekle(
                    "docker-sir", Onem.YUKSEK, no, "İmajın içine parola veya anahtar yazılmış",
                    "ENV ve ARG değerleri imajda kalır; imajı indiren herkes okuyabilir.",
                    "Değeri çalıştırırken `--env-file` ile ver veya BuildKit secret kullan.",
                )  # fmt: skip
        elif komut == "RUN":
            if re.search(r"\b(?:curl|wget)\b[^|;&]*\|\s*(?:sudo\s+)?(?:ba|z)?sh\b", gerisi):
                ekle(
                    "docker-boru", Onem.ORTA, no, "İnternetten inen betik doğrudan çalıştırılıyor",
                    "Adres ele geçirilirse zararlı kod imajına girer.",
                    "Dosyayı indir, sağlama toplamını (checksum) doğrula, sonra çalıştır.",
                )  # fmt: skip
        elif komut == "ADD" and re.search(r"https?://", gerisi) and "--checksum" not in gerisi:
            ekle(
                "docker-add", Onem.DUSUK, no, "ADD ile uzaktan dosya indiriliyor",
                "İndirilen dosyanın değişmediği kontrol edilmiyor.",
                "`ADD --checksum=sha256:...` kullan.",
            )  # fmt: skip
        elif komut == "COPY" and not dockerignore_var and "--from" not in gerisi:
            if gerisi.split()[:1] in (["."], ["./"]):
                ekle(
                    "docker-ignore", Onem.ORTA, no, "Bütün klasör kopyalanıyor, .dockerignore yok",
                    "`.env` ve `.git` gibi dosyalar imajın içine girebilir.",
                    "`.dockerignore` oluşturup en az `.env` ve `.git` satırlarını ekle.",
                )  # fmt: skip
    if asamalar and kullanici.split(":")[0] in ("", "root", "0"):
        ekle(
            "docker-root", Onem.ORTA, kullanici_satiri, "Uygulama root olarak çalışıyor olabilir",
            "Uygulamada açık bulunursa saldırgan konteynerin tamamına hükmeder. Taban imaj "
            "kendi kullanıcısını tanımlıyorsa bu uyarı geçersizdir.",
            "Son aşamaya `RUN useradd -m app` ve `USER app` satırlarını ekle.",
        )  # fmt: skip
    return bulgular


def compose_tara(ad: str, metin: str) -> list[Bulgu]:
    bulgular = []
    for no, satir in enumerate(metin.split("\n"), 1):
        satir = re.sub(r"(^|\s)#.*", "", satir)
        if re.search(r"\bprivileged:\s*[\"']?true", satir, re.I):
            bulgular.append(
                Bulgu(
                    "compose-ayricalikli",
                    Onem.YUKSEK,
                    ad,
                    no,
                    "Konteyner tam yetkiyle çalışıyor",
                    "`privileged` açıkken konteynerden ana makineye geçmek kolaylaşır.",
                    "Satırı sil; gerekiyorsa yalnızca ihtiyaç duyulan yetkiyi `cap_add` ile ver.",
                )  # fmt: skip
            )
        elif "docker.sock" in satir:
            bulgular.append(
                Bulgu(
                    "compose-soket",
                    Onem.YUKSEK,
                    ad,
                    no,
                    "Docker soketi konteynere açılmış",
                    "Bu sokete erişen konteyner ana makinede root yetkisi elde edebilir.",
                    "Bağlantıyı kaldır veya kısıtlı bir soket vekili (socket proxy) kullan.",
                )  # fmt: skip
            )
    return bulgular
