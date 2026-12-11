# Nexus RAG bağımsız mühendislik denetimi

11 Aralık 2026 · Yerel çalışma dizini · v0.1.0

## Sonuç

Nexus RAG yerel bir portföy demosu olarak çalışıyor. Gerçek servislerle mevcut 209 backend testinin tamamı geçti. Düzeltmelerle sayı 214'e çıktı. Frontend'de 14 test geçti. İngilizce retrieval sonuçlarında BM25, dense ve hybrid + reranking Recall@5 değerleri yeniden üretildi. Düz hybrid önceki 0,868 yerine 0,882 verdi. Qwen 1.5B, elle incelendiğinde 68 yanıtlanabilir sorunun 52'sini doğru yanıtladı. Alıntı kapsamı 23/65, yanıtsız sorularda uygun ret 10/14 oldu. Bu seviyede model çıktıları ve veri izolasyonunda kalan riskler, ticari veya hassas veri kullanımı için sürüm engelidir. [Ölçümler](BENCHMARKS.md)

## Test ve dağıtım

| Kontrol | Gözlem |
|---|---|
| İlk çevrimdışı backend koşusu | 203 geçti, servis/model gerektiren 6 test atlandı. |
| İlk tam backend koşusu | 209 geçti. Ayrı PostgreSQL, Qdrant ve Redis servisleri, gerçek Celery işçisi ve önbellekteki retrieval modelleri kullanıldı. |
| Son tam backend koşusu | 214 geçti. Ruff, biçim kontrolü ve mypy ayrıca başarılı. |
| İzolasyon düzeltmelerinden sonraki koşu | Gerçek servisler ve yerel modellerle 219 backend testi geçti. Buna 59 entegrasyon testi dahil. Alembic şema kontrolü, Ruff ve mypy başarılı. |
| Şema | Alembic uygulanan şema ile ORM arasında ek değişiklik bulmadı. |
| Frontend | 14 test, ESLint, Prettier ve TypeScript/Vite üretim derlemesi başarılı. |
| Docker imajları ve Compose smoke | Her iki imaj güncel kaynakla derlendi. Ayrı yığında, kaynak kodu bağlamadan ve model önbelleğini salt okunur kullanarak 32 belge yaklaşık 21 saniyede işlendi. Kaynaklı yanıt, konu dışı ret ve ikinci kullanıcının erişiminin engellenmesi doğrulandı. |
| Git ve sırlar | Yerel main deposu oluşturuldu. .env, sanal ortamlar, Node bağımlılıkları ve yaygın anahtar uzantıları yok sayılıyor. Mevcut .env korundu. |
| Bağımlılık taraması | Linux hedefinde uv audit 128 paket için bilinen bildirim veya olumsuz proje durumu bulmadı. npm audit 256 paket için sıfır bildirim döndürdü. Taban imajı ve işletim sistemi paketleri bu taramaların dışında. |

## Uygulama ve AI doğrulaması

| Alan | Denetim sonucu |
|---|---|
| Ayrıştırma ve indeksleme | PDF, DOCX, HTML, CSV, Markdown ve TXT destekleniyor. Tür ve boyut kontrolü, PDF sayfa ve arşiv sınırları, parça konum bilgileri ve hatalı yüklemeler testlerle kapsanıyor. Taranmış PDF için OCR gerekir. |
| Parçalama | Section, sentence, recursive ve fixed stratejileri mevcut. Alıntı etiketleri tam eşleşme gerektirir. Çakışan parçalar nDCG ve Precision'ı etkiler, Recall benzersiz kanıtı sayar. |
| Retrieval | Normalize edilmiş BGE vektörleri kosinüs aramasında kullanılıyor. Uygulama, BM25 istatistiklerini PostgreSQL'de görünür güncel pasajlardan hesaplıyor. Sentetik değerlendirme Qdrant koleksiyonunun tamamını kullanır. RRF sıraları birleştirir, MiniLM aday havuzunu yeniden sıralar. |
| Bağlam ve alıntı | Geçerli kaynak numarası ve ilgili kanıt ayrı. Bağlam bütçesi, tekrar eleme ve kanıt eşiği modelin gördüğü pasajları etkiler. Seyrek ya da küçük bağlamda toplam metin bütçesi, parça sayısından daha adil bir chunking karşılaştırması sağlayabilir. |
| Prompt injection | Güvenilmeyen pasajlar sistem mesajından ayrı, rastgele kimlikli ayraçlarla işleniyor. Şüpheli içerik flag ile işaretleniyor. Model araç kullanamıyor. Testler biçimleme ve uygulama davranışını kapsıyor. Modelin farklı dillerde veya encode edilmiş talimatlara ne sıklıkla uyduğu ölçülmedi. |
| Yanıtlanabilirlik | Konu benzerliği, sorunun cevabının mevcut olduğunu göstermez. İngilizce test diliminde dense eşik 7 yanıtsız sorunun hiçbirini kesmedi. Qwen elle incelendiğinde 4 yanıtsız soruda bilgi uydurdu veya kaynakta olmayan çıkarım yaptı. |

## Düzeltilen bulgular

1. **Yüksek · Geçmiş sohbet verisinin yeniden açılması.** Kısıtlanan belgelerin eski yanıt metni, kaynak parçacıkları ve model geçmişi erişim değişikliğinden sonra kullanılabiliyordu. Güncel API, tüm izlenen kaynakların görünürlüğünü yeniden kontrol ediyor. Kaynağı tespit edilemeyen eski yanıtlar arayüzde ve geçmişte gizleniyor. Mesajlar saklanmaya devam ediyor.
2. **Yüksek · Yeni indeks sürümünü silen eşzamanlılık.** Eski işin geniş Qdrant temizliği daha yeni bir işin henüz yayımlanmayan vektörlerini silebiliyordu. Eski sürüm temizliğini sürüm aralığıyla sınırlandırdım. Geçersiz iş sadece kendi sürümünü hedefliyor.
3. **Orta · Kesintide bırakılan değerlendirme indeksi.** Temizlik indeksleme tamamlandıktan sonra kuruluyordu. Şimdi başarısız veya iptal edilen indeksleme de aynı kapsamda. Web değerlendirmeleri bellek içinde. Uzak CLI koleksiyonları yalnızca değerlendirmeye özgü bir adla tutulur. Süreç zorla öldürülürse bu koleksiyon kimliğiyle hedefli temizlik yapılabilir.
4. **Orta · Ölçüm yanlılığı.** Sayısal alt dizi eşleşmesi, sağlayıcı hatalarının paydadan düşmesi ve boş çıktının başarılı ret sayılması düzeltilmiştir. İndeksin tam kayıt sayısı doğrulanıyor. Soru düzeyinde retrieval, bağlam ve üretim başarısızlıkları incelenebiliyor.
5. **Takip düzeltmesi · BM25 istatistikleri ve yinelenen dosyalar.** BM25 istatistikleri artık sorgulayan kişinin erişebildiği güncel pasajlardan hesaplanıyor. Aynı dosyayı başka bir kullanıcı kısıtlı yüklemişse paylaşılan veya kısıtlı yükleme kendi kapsamında normal şekilde devam ediyor. Testler görünürlük değişikliklerini, belge değiştirmeyi ve SQLite şema geçişinde pasajların korunmasını kapsıyor.

## Değerlendirme tasarımının sınırları

İngilizce küme 32 sentetik belge ve 82 soru içeriyor. Dev ile test aynı alıntıyı paylaşmıyor, fakat 15 belgeyi paylaşıyor. İki dilimde benzer şablonlar ve ürün aileleri var. Önceki chunking ve retrieval varsayılanları tüm küme üzerinde denenmiş. Bu yüzden test puanları bağımsız belge veya müşteri genellemesi sayılamaz. Soru bazında bootstrap, aynı belgeden gelen örnekleri bağımsız varsayar ve belirsizliği dar gösterebilir. Çok sayıdaki strateji karşılaştırması için hata düzeltmesi yapılmamış.

Qwen'in 23 alıntılı çıktısının 18'inde ana yanıt alıntılanan pasajlarla destekleniyordu. Bu inceleme aynı ayarlarla yeniden elde edilen pasajlara dayanır. İlk Qdrant ölçüm girişiminde test temizliği eski değerlendirme koleksiyonlarını kaldırdı. Qdrant günlükleri iki koleksiyon silme işlemini doğruladı. Son ölçüm ayrı değerlendirme ad alanında tamamlandı ve test servisi durdurulmadan önce sıfır koleksiyon kaldığı kontrol edildi.

Türkçe kümede dört belge, sekiz pasaj ve on bir soru var. Altı stratejinin Recall@5'i 1,000. Daha ayırt edici ölçüm Recall@1 oldu. Dense 0,625, diğer beş strateji 0,875. BM25 ve hybrid MRR@10 değeri 1,000, Dense değeri 0,838. Bu ölçüm Windows karakter işleme, benzer dokümanlar ve çoklu kanıt yolunu sınar. Türkçe model karşılaştırması ve uzun belge performansı açık kalıyor.

## Açık güvenlik ve işletim riskleri

- Özel sağlayıcı adresleri ağ erişim listesinden ve DNS kontrolünden geçiyor. DNS kontrolü ile bağlantı arasında pencere bulunuyor. Ağ seviyesinde egress sınırı ve yerel model hizmetinin erişim denetimi önemlidir.
- Daha önce istemcilere veya sağlayıcılara teslim edilen veri geri alınamaz. Yüklenen dosyalar uygulama içinde diskte ayrıca şifrelenmez. Yedek ve şifreleme anahtarı prosedürleri işletmeciye aittir.
- Yük, OCR, gerçek müşteri verisi, ücretli uç noktalar, adversarial model değerlendirmesi ve daha güçlü bir yerel model bu koşunun dışında kaldı. Uzak CI kanıtı ve Docker taban imajlarının paket taraması yayımdan önce tamamlanmalıdır.

## Sürüm hazırlığı

Demo, mimari, Türkçe teknik kılavuz, CI ve sürüm kontrol listesi yerel depoda hazır. İlk commit, uzak CI ve kamuya açma kararı açık. Herhangi bir uzak depoya push veya kamusal dağıtım yapılmadı. Mevcut Docker veri hacimleri korundu. [v0.1.0 kontrol listesi](RELEASE_CHECKLIST.md)
