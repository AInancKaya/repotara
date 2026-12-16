# repotara

GitHub repolarındaki güvenlik sorunlarını bulan ve **Türkçe, sade bir dille** açıklayan komut satırı aracı.
Her bulguda sorunun yerini, neden önemli olduğunu ve nasıl çözüleceğini gösterir.

```text
$ tara ornek-repo
36 dosya tarandı.

[YÜKSEK] Parola veya anahtar gibi görünen değer (djan****)
  Yer:   proje/settings.py:24
  Neden: Değişken adı ve değerin rastgeleliği bunun gerçek bir sır olabileceğini gösteriyor.
  Çözüm: Önce anahtarı ilgili serviste iptal edip yenile. Sonra koddan silip ortam değişkenine
         taşı. ...
```

## Neleri kontrol eder?

| Alan | Kontroller |
|---|---|
| Sırlar | AWS, GitHub, OpenAI, Anthropic, Google, Stripe, Slack, Telegram ve Hugging Face anahtarları, özel anahtarlar, koda yazılmış parolalar, `.env` ve veritabanı dosyaları |
| Git geçmişi (`--gecmis`) | Artık dosyalarda olmayan sırların ilk eklendiği commit, dosya ve satır |
| Bağımlılıklar | `requirements*.txt`, `uv.lock`, `poetry.lock`, `package-lock.json` içindeki sürümlerin [OSV.dev](https://osv.dev) kayıtlarındaki açıkları |
| Docker | root kullanıcı, sabitlenmemiş imaj, imaja yazılmış sırlar, `curl \| sh`, `privileged`, Docker soketi |

## Kullanım

Python 3.11+, git ve [uv](https://docs.astral.sh/uv/) gerekir. Kurmadan denemek için:

```bash
uvx --from git+https://github.com/AInancKaya/repotara tara sahip/repo
```

Kurmak için repo klasöründe:

```bash
uv tool install .
tara .                      # yerel klasör
tara sahip/repo             # GitHub reposu
tara sahip/repo --json      # makine tarafından okunabilir çıktı
tara . --cevrimdisi         # internete hiç bağlanmadan
tara . --gecmis             # silinmiş ama git geçmişinde kalmış sırları da ara
```

Yanlış alarm veren satıra `tara: yoksay` yorumu eklenir.

| Çıkış kodu | Anlamı |
|---|---|
| 0 | YÜKSEK veya KRİTİK bulgu yok |
| 1 | En az bir YÜKSEK veya KRİTİK bulgu var |
| 2 | Hata oluştu veya tarama eksik kaldı |

## Gizlilik ve güvenlik

- Bulunan anahtarlar her çıktıda maskelenir ve hiçbir yere gönderilmez.
- OSV.dev'e yalnızca paket adları ve sürümleri gider. `--cevrimdisi` bunu da kapatır.
- Taranan reponun kodu çalıştırılmaz, sembolik bağları izlenmez.
- Yapılamayan kontrol temiz sayılmaz, uyarı olarak gösterilir.

## Sınırlar

- `--gecmis` yalnızca sırları arar ve bir dala, etikete veya stash'e bağlı commit'leri görür. Eski bağımlılık sürümleri ve Docker ayarları kontrol edilmez.
- Sürümü sabitlenmemiş paketlerin açıkları kontrol edilemez.
- Kod mantığındaki açıkları (SQL injection gibi) aramaz.
- "Bulgu yok" sonucu reponun güvenli olduğunu kanıtlamaz. Kapsamlı tarama için Gitleaks ve Trivy gibi araçları da kullan.

## Geliştirme

```bash
uv sync
uv run pytest
uv run ruff check .
```

Testler internete bağlanmaz. Tasarım kararları [docs](docs/superpowers/specs/2026-12-17-repotara-design.md) klasöründedir.

Bu proje Claude yardımıyla geliştirildi. Lisans: MIT.
