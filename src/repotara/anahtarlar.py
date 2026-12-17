"""Koda gömülmüş anahtar ve parolaları bulur."""

import math
import re
from collections import Counter, deque
from collections.abc import Iterable, Iterator
from itertools import islice
from pathlib import PurePosixPath

from .modeller import Bulgu, Onem

IPTAL = (
    "Önce anahtarı ilgili serviste iptal edip yenile. Sonra koddan silip ortam değişkenine taşı. "
    "Yalnızca silmek yetmez: eski hali git geçmişinde kalır."
)

# (kural, servis, önem, desen)
BILINEN = [
    ("aws-anahtari", "AWS erişim anahtarı", Onem.KRITIK, r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    (
        "github-tokeni", "GitHub erişim tokeni", Onem.KRITIK,
        r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})",
    ),
    ("anthropic-anahtari", "Anthropic API anahtarı", Onem.KRITIK, r"\bsk-ant-[\w-]{20,}"),
    (
        "openai-anahtari", "OpenAI API anahtarı", Onem.KRITIK,
        r"\bsk-(?:(?:proj|svcacct)-[\w-]{20,}|[A-Za-z0-9]{40,}\b)",
    ),
    ("stripe-anahtari", "Stripe canlı anahtarı", Onem.KRITIK, r"\b[sr]k_live_[A-Za-z0-9]{20,}"),
    ("slack-tokeni", "Slack tokeni", Onem.KRITIK, r"\bxox[abprs]-[A-Za-z0-9-]{20,}"),
    ("huggingface-tokeni", "Hugging Face tokeni", Onem.KRITIK, r"\bhf_[A-Za-z0-9]{30,}"),
    # Firebase web anahtarları herkese açık olabilir; bu yüzden KRİTİK değil.
    ("google-anahtari", "Google API anahtarı", Onem.YUKSEK, r"\bAIza[\w-]{35}"),
    ("telegram-tokeni", "Telegram bot tokeni", Onem.YUKSEK, r"\b\d{8,10}:AA[\w-]{33}\b"),
    (
        "ozel-anahtar", "Özel anahtar (private key)", Onem.KRITIK,
        r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----",
    ),
]  # fmt: skip
BILINEN = [(k, s, o, re.compile(d)) for k, s, o, d in BILINEN]

BAGLANTI = re.compile(r"\b[a-z][a-z0-9+]{2,15}://[^\s:/@'\"]+:([^\s/@'\"]{4,})@", re.I)
_AD = (
    r"\b[\w-]*(?:password|passwd|parola|sifre|secret|api[_-]?key|secret[_-]?key|"
    r"access[_-]?key|private[_-]?key|(?:access|auth|bot|api)[_-]?token|token)"
)
TIRNAKLI = re.compile(_AD + r"[\"']?\s*[:=]\s*[\"']([^\"'\s]{8,200})[\"']", re.I)
TIRNAKSIZ = re.compile(
    r"^\s*(?:export\s+)?" + _AD + r"\s*[:=]\s*([^\s\"'#]{8,200})\s*(?:#.*)?$", re.I
)
TIRNAKSIZ_UZANTILAR = {".env", ".ini", ".cfg", ".conf", ".properties", ".yml", ".yaml"}

YER_TUTUCU = re.compile(
    r"example|your|change|placeholder|dummy|sample|xxxx|\*\*\*|\.\.\.|1234|test|fake|"
    r"password|parola|sifre|secret|\$\{|\$\(|\{\{|^\$\w+$|^<.*>$|^\{.*\}$|^(?:none|null|true|false|undefined)$",
    re.I,
)
ORNEK_YOL = re.compile(
    r"(?:^|/)(?:tests?|__tests__|docs?|examples?|fixtures)/|"
    r"(?:^|/)test_|\.(?:md|rst)$|\.(?:test|spec)\.",
    re.I,
)
PENCERE = 200  # özel anahtarın gövdesi için ileriye bakılan satır sayısı
ORNEK_EKLERI = (".example", ".sample", ".template", ".dist")


def maskele(deger: str) -> str:
    return deger[:4] + "****" if len(deger) >= 16 else "****"


def _entropi(deger: str) -> float:
    n = len(deger)
    return -sum(a / n * math.log2(a / n) for a in Counter(deger).values())


def _gercek_gibi(deger: str) -> bool:
    """Rastgele görünen değerleri, kelime ve yer tutuculardan ayırır."""
    return (
        not YER_TUTUCU.search(deger)
        and _entropi(deger) >= 2.8
        and any(c.isdigit() for c in deger)
        and any(c.isalpha() for c in deger)
    )


def _env_mi(ad: str) -> bool:
    dosya = PurePosixPath(ad).name
    env = dosya == ".env" or dosya.startswith(".env.") or dosya.endswith(".env")
    return env and not dosya.endswith(ORNEK_EKLERI)


def dosya_adi_tara(ad: str) -> list[Bulgu]:
    """İçeriği okunmadan, yalnızca adıyla anlaşılan sorunlar."""
    if PurePosixPath(ad).suffix.lower() not in {".sqlite", ".sqlite3", ".db"}:
        return []
    return [
        Bulgu(
            "veritabani-dosyasi",
            Onem.YUKSEK,
            ad,
            1,
            "Veritabanı dosyası repoda",
            "İçinde kullanıcı kayıtları, parola özetleri veya oturumlar olabilir.",
            "`.gitignore` dosyasına ekle ve `git rm --cached` ile takipten çıkar. Gerçek veri "
            "varsa git geçmişinden de temizle.",
        )  # fmt: skip
    ]


def env_dosyasi_tara(ad: str) -> list[Bulgu]:
    if not _env_mi(ad):
        return []
    return [
        Bulgu(
            "env-dosyasi",
            Onem.ORTA,
            ad,
            1,
            ".env dosyası git tarafından yok sayılmıyor",
            "Bu dosyalar genelde gerçek parolaları tutar ve yanlışlıkla yayınlanabilir.",
            "`.gitignore` dosyasına `.env` ekle, `git rm --cached` ile takipten çıkar, "
            "yerine değerleri boş bir `.env.example` koy.",
        )  # fmt: skip
    ]


def _satir_tara(ad: str, no: int, satir: str, tirnaksiz: bool) -> tuple[Bulgu, str] | None:
    for kural, servis, onem, desen in BILINEN:
        for m in desen.finditer(satir):
            if "EXAMPLE" in m[0] or "xxxx" in m[0].lower():
                continue
            gorunen = "" if kural == "ozel-anahtar" else f" ({maskele(m[0])})"
            bulgu = Bulgu(
                kural, onem, ad, no, f"{servis} kodun içinde{gorunen}",
                "Bu dosyayı gören herkes anahtarı senin adına kullanabilir.", IPTAL,
            )  # fmt: skip
            return bulgu, m[0]

    m = BAGLANTI.search(satir)
    if m and not YER_TUTUCU.search(m[1]) and not re.search(r"@(?:localhost|127\.)", satir):
        bulgu = Bulgu(
            "baglanti-parolasi", Onem.YUKSEK, ad, no, "Bağlantı adresinde parola var",
            "Adresin içindeki kullanıcı adı ve parola açıkça okunuyor.", IPTAL,
        )  # fmt: skip
        return bulgu, m[1]

    m = TIRNAKLI.search(satir) or (TIRNAKSIZ.search(satir) if tirnaksiz else None)
    if m and _gercek_gibi(m[1]):
        ornek = bool(ORNEK_YOL.search(ad)) or ad.endswith(ORNEK_EKLERI)
        bulgu = Bulgu(
            "genel-sir", Onem.DUSUK if ornek else Onem.YUKSEK, ad, no,
            f"Parola veya anahtar gibi görünen değer ({maskele(m[1])})",
            "Değişken adı ve değerin rastgeleliği bunun gerçek bir sır olabileceğini gösteriyor.",
            IPTAL + " Gerçek değilse satıra `tara: yoksay` yorumu ekle.",
        )  # fmt: skip
        return bulgu, m[1]
    return None


def _ozel_anahtar_kimligi(satirlar: Iterable[tuple[int, str]], baslik: str) -> str:
    """Anahtarın gövdesi. Başlık satırı bütün anahtarlarda aynı olduğu için ayırt etmez."""
    (no, ilk), *sonrakiler = satirlar
    kalan, son, _ = ilk.partition(baslik)[2].partition("-----END")
    if son:  # anahtarın tamamı tek satırda
        return baslik + kalan
    parcalar = kalan.split()[:1]
    for uzaklik, (sonraki_no, satir) in enumerate(sonrakiler, 1):
        if sonraki_no != no + uzaklik or "-----END" in satir:
            break
        parcalar.append(satir.strip())
    return baslik + "".join(parcalar)


def sirlari_bul(
    ad: str, satirlar: Iterable[tuple[int, str]], yoksayilanlar_dahil: bool = False
) -> Iterator[tuple[Bulgu, str]]:
    """(bulgu, maskesiz değer). Değer yalnızca karşılaştırma içindir, çıktıya yazılmaz."""
    tirnaksiz = _env_mi(ad) or PurePosixPath(ad).suffix.lower() in TIRNAKSIZ_UZANTILAR
    satirlar = iter(satirlar)
    pencere = deque(islice(satirlar, PENCERE))  # dosyanın tamamı bellekte tutulmaz
    while pencere:
        no, satir = pencere[0]
        kalan = list(pencere) if "PRIVATE KEY-----" in satir else []
        pencere.popleft()
        pencere.extend(islice(satirlar, 1))
        if "tara: yoksay" in satir and not yoksayilanlar_dahil:
            continue
        sonuc = _satir_tara(ad, no, satir[:5000], tirnaksiz)
        if sonuc:
            bulgu, deger = sonuc
            if bulgu.kural == "ozel-anahtar":
                deger = _ozel_anahtar_kimligi(kalan, deger)
            yield bulgu, deger


def anahtar_tara(ad: str, metin: str) -> list[Bulgu]:
    """Satır başına en fazla bir bulgu döndürür."""
    satirlar = enumerate(metin.split("\n"), 1)
    return env_dosyasi_tara(ad) + [b for b, _ in sirlari_bul(ad, satirlar)]


def mevcut_degerler(ad: str, satirlar: Iterable[tuple[int, str]]) -> set[str]:
    """Dosyada şu an duran sırlar; `tara: yoksay` ile işaretlenenler dahil."""
    return {deger for _, deger in sirlari_bul(ad, satirlar, yoksayilanlar_dahil=True)}
