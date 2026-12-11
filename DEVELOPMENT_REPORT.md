# Geliştirme raporu

## Uygulama değişiklikleri

- Değerlendirme koleksiyonunun kimliği indeksleme öncesinde belirleniyor. Kısmi indeksleme, hata ve iptal de temizleme kapsamına alındı. Web değerlendirmeleri ve varsayılan CLI koşusu bellek içi Qdrant kullanıyor. Uzak sunucu açıkça seçildiğinde eval_ ad alanı ve tek koleksiyon için temizleme komutu kullanılıyor.
- Kayıtlı sohbet yanıtlarının kaynak erişimi yeniden denetleniyor. Kaynağı kısıtlanan, silinen veya eski veri biçiminde kökeni belirlenemeyen yanıtlar arayüzde saklanıyor ve model geçmişinden çıkarılıyor. Mesajlar veritabanında korunuyor.
- Sürüm temizliği yalnızca önceki sürümleri veya başarısız işin kendi sürümünü hedefliyor. Daha yeni bir işin hazırladığı vektörler korunuyor.
- Değerlendirme raporu indeks kayıt sayısını doğruluyor, retrieval ile bağlamın kanıt kapsamını ölçüyor, boş model çıktısını başarılı ret saymıyor ve sayısal alt dizi eşleşmelerini engelliyor.
- Türkçe sentetik sorular ayrı dizinde. CI kilitli bağımlılık kurulumunu izliyor, yok sayılmış dosyaları denetliyor ve servis hatalarında Compose günlükleri topluyor.
- BM25, IDF ve adayları yalnızca kullanıcının görmeye yetkili olduğu güncel pasajlardan hesaplıyor. Bu yol görünür koleksiyonu sorgu başına tarar. Paylaşılan yüklemeler bilgi tabanı içinde, kısıtlı yüklemeler yükleyicinin kendi kısıtlı dosyaları içinde tekilleştiriliyor. 0002 geçişi mevcut dosya ve pasajları korur. Farklı erişim kapsamlarında aynı dosyanın kopyaları oluştuktan sonra 0001'e geri dönüş bu kopyaları koruyarak hata verir.

## Yerel doğrulama komutları

~~~powershell
cd backend
uv sync --frozen
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy
uv run --no-sync pytest -q
cd ../frontend
npm ci
npm run lint
npm test
npm run build
~~~

Gerçek servis testi için ayrı Docker Compose test yığınını ve CONTRIBUTING.md içindeki bağlantı değişkenlerini kullanın. Öğrenilmiş retrieval modellerini doğrulamak için `uv sync --frozen --extra ml` sonrasında NEXUS_TEST_MODELS=1 ayarlayın. Koşular ve kalan işler [denetim raporunda](AUDIT_REPORT.md).
