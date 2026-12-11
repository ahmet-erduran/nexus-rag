# Nexus RAG başlangıç kılavuzu

Nexus RAG, yüklediğiniz belgelerde arama yapar. Bir soru sorduğunuzda ilgili pasajları bulur ve cevabın yanında kaynaklarını gösterir. İlk denemede depodaki sentetik dosyaları kullanın.

## Kurulum

Docker Desktop çalışır durumda olmalı ve Linux container kullanmalı. Terminali projenin kök dizininde açın. Python 3 ve Docker Compose v2 gerekir. İlk derleme paket depolarına, ilk model açılışı Hugging Face'e erişir.

~~~powershell
python scripts/create_env.py
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 300
python scripts/smoke_test.py http://127.0.0.1:8080
~~~

Kurulum betiği .env oluşturur. Bu dosya zaten varsa mevcut anahtarları kullanın. Dosyayı Git'e eklemeyin. Yerel HTTP denemesinde bağlama adresini 127.0.0.1 olarak bırakın. Yayımlanacak bir kurulumda TLS kullanın ve NEXUS_COOKIE_SECURE=true ayarlayın.

## Beş dakikalık demo

Süreyi yığın çalışmaya başladıktan sonra ölçün. Ek model kullanmadan demo yapılabilir.

| Süre | İşlem | Beklenen gözlem |
|---|---|---|
| 0:00–1:00 | Yerel arayüzü açın, hesap ve bir bilgi tabanı oluşturun. | Belge yönetimi ekranı açılır. |
| 1:00–2:00 | [Kıvılcım](../eval/dataset-tr/documents/istasyon-kivilcim.md) ve [Poyraz](../eval/dataset-tr/documents/istasyon-poyraz.md) dosyalarını yükleyin. | İki dosya işlenir ve durumları hazır olur. |
| 2:00–3:00 | Chat ekranında “Kıvılcım istasyonunun pil ömrü kaç aydır?” sorun. Sonuç zayıfsa BM25'i seçin. | Kıvılcım belgesindeki 18 ay ifadesini kaynak önizlemesinde bulun. |
| 3:00–4:00 | Retrieval ekranında aynı sorguyu BM25, Dense ve Hybrid ile karşılaştırın. | Farklı sıralamalar ve Hybrid'de RRF aşaması görünür. |
| 4:00–5:00 | Poyraz pilinin markasını sorun ve kaynakları açın. | Kaynakta marka bilgisi yoktur. Alıntılayan kip konuya yakın bir pasajı yine de gösterebilir. |

Yerel arayüz [localhost:8080](http://localhost:8080) adresinde açılır. Servis durumunu görmek için `docker compose ps`, açılış hatalarını okumak için `docker compose logs --tail 100 api worker` çalıştırın. Durdurmak için `docker compose stop` kullanın.

## Yerel dil modeli

Ollama hazır ve model yüklüyse **Models** ekranında yerel adresi ve `ollama list` çıktısındaki model adını girin. Ollama aynı Compose yığınındaysa adres `http://ollama:11434` olur. Bir dil modelinin kaynak numarası vermesi, metindeki iddianın doğrulandığı anlamına gelmez.

Kod ve mülakat hazırlığı için [Türkçe teknik kılavuz](../PROJECT_GUIDE.md), ölçüm komutları için [benchmark kılavuzu](../BENCHMARKS.md).
