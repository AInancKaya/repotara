# repotara: tasarım

**Amaç:** Yeni başlayan bir geliştirici `tara <repo>` yazsın; sızmış anahtarları, açığı bilinen bağımlılıkları ve riskli Docker ayarlarını Türkçe açıklama ve çözümle görsün.
**Neden:** Siber güvenlik alanında gösterilebilir, gerçekten çalışan bir portföy projesi.

## Kapsam
- Hedef: yerel klasör, `sahip/repo` veya GitHub adresi.
- Bulgular önem sırasıyla: KRİTİK, YÜKSEK, ORTA, DÜŞÜK. Her birinde dosya, satır, neden, çözüm.
- `--json`, `--cevrimdisi`. Çıkış kodu: 0 temiz, 1 YÜKSEK veya üstü bulgu var, 2 hata/eksik tarama.

## Kurallar
- Anahtarlar her çıktıda maskelenir ve hiçbir yere gönderilmez.
- OSV.dev'e yalnızca paket adı ve sürümü gider; `--cevrimdisi` bunu kapatır.
- Taranan repo güvenilmezdir: kodu çalıştırılmaz, sembolik bağlar izlenmez, kontrol karakterleri temizlenir.
- Yapılamayan kontrol "temiz" gibi gösterilmez, uyarı verilir.
- Çalışma zamanı bağımlılığı yok; Python 3.11+.

## Kapsam dışı (ilk sürüm)
Git geçmişi, özel kural dosyası, otomatik düzeltme, web arayüzü.

## Yaklaşımlar
1. **Kendi küçük motorumuz + OSV (seçildi):** kurulumu kolay, öğretici; kural sayısı az.
2. Gitleaks/Trivy çıktısını Türkçeleştirmek: kapsam geniş, ama iki ek kurulum ister ve portföy değeri düşük.
3. Yalnızca LLM ile tarama: anahtarları dışarı gönderir; gizlilik kuralına aykırı.
