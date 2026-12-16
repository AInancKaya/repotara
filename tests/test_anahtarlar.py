import pytest

from repotara.anahtarlar import anahtar_tara, maskele
from repotara.modeller import Onem

# Parçalı yazılır: gerçek anahtar sanılmasın.
AWS = "AKIA" + "Q7ZK2M9XW4RT6YPL"
GITHUB = "ghp_" + "a8Kd93LmQz71XcVbNw52RtYuPo64EsHj0GfT"


@pytest.mark.parametrize(
    "deger",
    [
        AWS,
        GITHUB,
        "AIza" + "SyD3k9Lm2Qx7Vb5Nw8Rt1Yu4Po6Es0Hj_Gf",
        "sk-ant-" + "api03-a8Kd93LmQz71XcVbNw52RtYu",
        "sk-proj-" + "a8Kd93LmQz71XcVbNw52RtYuPo64",
        "sk_live_" + "a8Kd93LmQz71XcVbNw52RtYu",
    ],
)
def test_bilinen_anahtarlar_bulunur_ve_maskelenir(deger):
    (b,) = anahtar_tara("app.py", f"x = 1\nKEY = '{deger}'\n")
    assert b.satir == 2
    assert b.onem >= Onem.YUKSEK
    assert deger not in repr(b)


def test_ozel_anahtar():
    (b,) = anahtar_tara("id_rsa", "-----BEGIN " + "RSA PRIVATE KEY-----\nabc")
    assert b.onem == Onem.KRITIK


def test_genel_parola_atamasi():
    deger = "x9" + "Kq2!mZp7Lw"
    (b,) = anahtar_tara("ayar.py", f'db_password = "{deger}"')
    assert deger not in repr(b)


def test_baglanti_adresindeki_parola():
    (b,) = anahtar_tara("a.py", "u = 'postgres://ali:" + "gT5rW9qLz@db.sirket.com/x'")
    assert "gT5rW9qLz" not in repr(b)


@pytest.mark.parametrize(
    "satir",
    [
        'password = "your-password-here"',
        'api_key = os.environ["API_KEY"]',
        'API_KEY = "${API_KEY}"',
        'password = "changeme"',
        "url = 'postgres://user:password@localhost/db'",
        "token = get_token(request)",
        'secret_name = "x"',
        "AKIA" + "IOSFODNN7EXAMPLE",
    ],
)
def test_yer_tutucular_elenir(satir):
    assert anahtar_tara("a.py", satir) == []


def test_yoksay_isareti():
    assert anahtar_tara("a.py", f"k = '{AWS}'  # tara: yoksay") == []


def test_test_dosyasinda_genel_bulgu_dusuk():
    (b,) = anahtar_tara("tests/a.py", 'password = "x9' + 'Kq2mZp7Lw"')
    assert b.onem == Onem.DUSUK


def test_env_dosyasi():
    bulgular = anahtar_tara(".env", "DEBUG=1\n")
    assert [b.kural for b in bulgular] == ["env-dosyasi"]
    assert anahtar_tara(".env.example", "DEBUG=1\n") == []


def test_env_icinde_tirnaksiz_deger():
    kurallar = {b.kural for b in anahtar_tara(".env", "DB_PASSWORD=x9" + "Kq2mZp7Lw\n")}
    assert kurallar == {"env-dosyasi", "genel-sir"}


def test_maskele():
    assert maskele("kisa") == "****"
    assert maskele(AWS) == "AKIA****"


def test_dolar_iceren_django_anahtari():
    deger = "django-" + "insecure-0k#x$9v!t2q^w7z(m&5r)b8n"
    (b,) = anahtar_tara("settings.py", f"SECRET_KEY = '{deger}'")
    assert b.onem == Onem.YUKSEK and deger not in repr(b)


@pytest.mark.parametrize(
    "deger", ["$API_KEY_2024x", "${API_KEY_9x}", "{{ api_key_9 }}", "<anahtar9x>"]
)
def test_degisken_basvurulari_elenir(deger):
    assert anahtar_tara("a.py", f'api_key = "{deger}"') == []
