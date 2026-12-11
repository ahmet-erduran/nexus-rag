# Nexus RAG teknik kılavuzu

## Bir soruyu uçtan uca izleyin

Dil modeli yanıtı olasılıksal olarak üretir. Belgeler değiştiğinde modeli yeniden eğitmek yerine, soruyla ilişkili parçaları çalışma anında bulup modele verirsiniz. Retrieval-Augmented Generation (RAG) bu iki işlemi birleştirir. Retrieval aşamasının çıktısı sıralanmış pasajlar, generation aşamasının çıktısı bu pasajlara dayanması beklenen bir cevaptır.

~~~mermaid
flowchart LR
    U[React arayüzü] --> A[FastAPI ve erişim denetimi]
    A --> F[Dosya deposu]
    A --> R[Redis ve Celery kuyruğu]
    R --> W[İşçi: ayrıştır ve parçala]
    F --> W
    W --> P[(PostgreSQL: metin ve roller)]
    W --> Q[(Qdrant: vektörler)]
    A --> Q
    Q --> P
    P --> C[Birleştir, yeniden sırala ve bağlamı kur]
    C --> M[Ollama veya alıntılayan kip]
    M --> U
~~~

1. **Ayrıştırma ve parçalama.** `ingestion/parsers.py` dosyadan metin ve sayfa, satır veya bölüm konumu çıkarır. `ingestion/chunking.py` metni parçalar. Küçük parçaların alıntıları daha kesin, büyük parçaların bağlamı daha geniştir. Bir kanıt iki parçanın sınırında kalırsa tek pasajda tam eşleşme kaybolur. Taranmış PDF için ayrı bir OCR aşaması gerekir.
2. **Yoğun vektör.** `embeddings/base.py` her parçayı sabit boyutlu bir sayı dizisine dönüştürür. İki birim vektörün iç çarpımı kosinüs benzerliğidir. Yakın anlamlı sorular yakın vektörler üretebilir. Parçaları indekslerken kullanılan model değişirse aynı bilgi tabanını yeniden indeksleyin. Vektör büyüklüğünün aynı olması uzayların uyumlu olmasını garanti etmez.
3. **BM25.** `retrieval/bm25.py` bir terimin parçada kaç kez geçtiğini, öneminin tekrarlarla doygunluğa ulaşmasını ve pasaj uzunluğunu hesaba katar. Uygulama IDF hesabına yalnızca sorguyu yapan kullanıcının erişebildiği güncel pasajları katar. Nadir bir ürün kodu bu sayede sık kullanılan bir sözcükten daha ayırt edici olabilir. Uzunluk hesabı sabit bir ortalamaya dayanır ve varsayılan analiz İngilizce kök bulma kullanır.
4. **RRF.** Yoğun aramanın kosinüs skoru ile BM25 skoru farklı ölçektedir. Reciprocal Rank Fusion her listenin birinci sırasını 1/(60+1), ikinci sırasını 1/(60+2) gibi ağırlıklandırır. Bir pasaj iki listede de bulunursa katkılar toplanır. `retrieval/fusion.py` bu işlemi yapar. Gerçek bir sorguda biri çok zayıfsa iki sıralamayı birleştirmek sonucu düşürebilir.
5. **Yeniden sıralama.** Cross-encoder soru ve pasajı aynı girdide okur. Pasajların vektörlerini bir kez üretip saklamak hızlıdır. Soru-pasaj çiftini birlikte değerlendirmek daha pahalıdır, bu yüzden adaylarla sınırlanır. İlk iki arama doğru pasajı aday havuzuna almadıysa cross-encoder onu geri getiremez. `retrieval/pipeline.py` aşamaları ve sürelerini kaydeder.
6. **Bağlam ve kanıt eşiği.** `generation/context.py` ilk sıradaki uygun pasajları numaralandırır, tekrarları atlar ve token bütçesini aşan pasajı geçer. Konu benzerliği eşiği belirgin biçimde konu dışı soruları engelleyebilir. Poyraz belgesinin pillerden bahsetmesi pil markasının belgede bulunduğunu göstermez.
7. **Üretim ve alıntı.** `generation/service.py` seçilen pasajları sisteme verir. Sistem mesajı kuralları, kullanıcı mesajı soru ve güvenilmeyen belge metnini taşır. `generation/citations.py` [1] gibi işaretleri mevcut kaynak listesiyle eşleştirir. Geçerli bir numara ile iddiayı gerçekten destekleyen bir pasaj iki ayrı ölçümdür. Token akışı tamamlanmadan görülen metin geçicidir.

## Bir sonuç neden yanlış olabilir?

Önce Retrieval ekranında doğru belgenin ve tam kanıtın ilk sıralarda olup olmadığına bakın. Uygun pasaj yoksa ayrıştırmayı, parça sınırını, kullanılan modeli ve aday sayısını inceleyin. Pasaj listede olduğu halde modele verilmediyse bağlam bütçesini ve kanıt eşiğini inceleyin. Pasaj model girdisinde olduğu halde yanıt yanlışsa modelin cevabını, alıntıyı ve kaynakta açıkça yazan bilgiyi karşılaştırın.

Recall@5, ilk beş pasajda bulunan benzersiz etiketli kanıtların oranıdır. İki belge gerektiren bir soru için sadece ilk belge bulunduysa 0,5 olur. MRR ilk ilgili sonucun sırasına bakar, dolayısıyla aynı örnekte ilk pasaj ilgiliyse 1 olabilir. nDCG, ilgili pasajlara üst sıralarda daha yüksek ağırlık verir. Yanıt kalitesi için ayrıca iddia doğruluğu, alıntı kapsamı, alıntının gerçekten desteklemesi ve yanıtsız sorularda gerekçeli ret ölçülür.

## İlk kod değişikliğiniz

1. [Türkçe veri setinden](eval/dataset-tr) bir soruyu Retrieval ekranında çalıştırın ve sıraları kaydedin.
2. BM25 ağırlığı veya aday sayısı gibi tek bir ayarı değiştirin. Hibrit skoru ve ilk ilgili pasajın sırasını açıklayın.
3. Ayarın etkisini sabit bir veri setiyle ölçün. Bir soru için geliştirdiğiniz ayarı aynı soruyla bağımsız test etmiş saymayın.
4. Regresyon testini etkilenen katmana ekleyin. İşlevsel testlerde hashing ve overlap hızlı ve deterministiktir. Gerçek model davranışı için ML ağırlıklarıyla ayrıca ölçüm yapın.

## Teknik mülakatta tartışın

- **Neden PostgreSQL ve Qdrant birlikte?** Vektör araması aday kimlikleri döndürür. PostgreSQL güncel belge sürümünü, metni ve erişim kararını taşır.
- **Neden belge metni komut sayılmıyor?** Bir yükleyici belgede model davranışını değiştirmeyi deneyebilir. Uygulama kaynakları ayrı biçimlendirir, şüpheli metni işaretler ve modele araç sunmaz. Model buna rağmen yanlış yanıt verebilir.
- **Neden 1.000 Recall@5 yeterli değil?** Küçük bir koleksiyonda ilk beş sonuç koleksiyonun çoğunu kapsayabilir. Parafraz, yakın değerler, farklı biçimler ve çoklu kanıtla yeni bir test gerekir.
- **Neden gereksiz ret de önemli?** Sadece yanıtsız sorulardaki başarıyı en üst düzeye çıkaran bir sistem her soruyu reddedebilir. Yanıtlanabilir sorulardaki başarısızlıkla birlikte raporlayın.

[Başlangıç ve demo](docs/BASLANGIC.md) · [Mimari](ARCHITECTURE.md) · [Ölçümler](BENCHMARKS.md)

## English technical reference

This guide explains the ideas behind Nexus RAG, where each one lives in the code, and what we
learned by measuring it. Numbers come from [BENCHMARKS.md](BENCHMARKS.md): 82 synthetic questions on
a small corpus. Read them as evidence about this setup, not as general truths.

1. [RAG in one minute](#rag-in-one-minute)
2. [Embeddings](#embeddings)
3. [Similarity search](#similarity-search)
4. [Vector databases](#vector-databases)
5. [Chunking strategies](#chunking-strategies)
6. [BM25](#bm25)
7. [Hybrid retrieval](#hybrid-retrieval)
8. [Reciprocal rank fusion](#reciprocal-rank-fusion)
9. [Reranking](#reranking)
10. [Context construction](#context-construction)
11. [RAG evaluation](#rag-evaluation)
12. [Security considerations](#security-considerations)
13. [Technical interview questions](#technical-interview-questions)

## RAG in one minute

A language model knows its training data, not your documents. Retrieval-augmented generation finds
relevant passages first and puts them into the prompt:

```mermaid
flowchart LR
  subgraph Indexing
    f[Files] --> p[Parse] --> c[Chunk] --> e[Embed] --> i[(Index)]
  end
  subgraph Answering
    q[Question] --> r[Retrieve] --> k[Rerank] --> x[Build context] --> m[Model] --> a[Cited answer]
  end
  i --> r
```

Most wrong answers of a RAG system have one of three causes: the passage was never retrievable
(parsing, chunking), it was retrievable but not retrieved (search, ranking), or it was retrieved and
the model misused it (prompt, model). The retrieval debugger exists to tell these apart.

## Embeddings

An embedding model maps text to a vector so that texts with similar meaning point in similar
directions. "How much holiday do I get?" lands near "Employees receive 30 days of vacation" although
they share almost no words.

Nexus RAG uses `BAAI/bge-small-en-v1.5`: 384 dimensions, about 130 MB, fast enough on a CPU.

- **Questions and passages are embedded differently.** This model expects an instruction in front of
  questions only. Forgetting it costs quality without any error message.
- **Input length is limited**, here to 512 tokens. Text beyond the limit is silently cut off, so
  the maximum chunk size stays below it.
- **Vectors of different models are not comparable.** Each knowledge base stores the name of its
  model, and search refuses to run after a change until the content is re-indexed.
- **Context helps.** The heading path is put in front of a passage before embedding. "Unused days
  must be used by 31 January" alone does not say that it is about Spain.

Code: [`embeddings/`](backend/src/nexus_rag/embeddings). `HashingEmbedder` is a deterministic stand-in
for tests. It matches words, not meaning.

## Similarity search

Cosine similarity measures the angle between two vectors:

$$\cos(a, b) = \frac{a \cdot b}{\lVert a \rVert \, \lVert b \rVert}$$

For vectors of length 1 this is the dot product, and it ranks exactly like Euclidean distance.

Comparing a question with every vector is exact, but its cost grows with the collection. Approximate
nearest neighbour indexes trade a little recall for speed. **HNSW**, which Qdrant uses, is a graph
with several layers: the sparse upper layers make long jumps, the dense bottom layer refines. `m`
(links per node) and `ef` (candidates kept while searching) trade memory and time for recall.

**The value of a similarity has no absolute meaning.** With this model, unrelated texts often score
0.4 to 0.5, and the right passage for a paraphrased question may only reach 0.55. A threshold
belongs to a model and has to be measured.

## Vector databases

A vector database adds to an index what an application needs: filtering during the search, updates
and deletes, persistence, and payloads.

Filtering deserves attention. Searching first and filtering afterwards can return nothing, because
all nearest neighbours may be forbidden. Qdrant applies the filter while walking the graph.

Two decisions in this project:

- **PostgreSQL is the source of truth.** Qdrant stores ids and access attributes, but no text. The
  two systems share no transaction, so the code orders its writes so that every possible crash
  leaves a harmless state (see [ARCHITECTURE.md](ARCHITECTURE.md#ingestion)).
- **One collection per knowledge base.** A forgotten filter cannot leak another tenant's data.

**Why not pgvector?** It would be a good choice: one system, one transaction. Qdrant was part of this
project's requirements, and it adds sparse vectors with built-in IDF.

## Chunking strategies

Passages are the unit of retrieval. Small ones are precise but lose context. Large ones keep
context, but their vector is an average over several topics, and they fill the prompt.

| Strategy | Splits at | Good for |
|---|---|---|
| `fixed` | A fixed number of tokens | Baseline, text without structure |
| `sentence` | Sentence ends | Prose |
| `recursive` | Paragraphs, then lines, then sentences, then words | Mixed content |
| `section` (default) | Headings first, then like `recursive` | Structured documents |

Overlap repeats the end of one passage at the start of the next, so a statement on the border stays
complete in at least one of them.

**What we measured.** The default was not the best on our dataset. With reranking, nDCG@10 was 0.924
for `sentence`, 0.910 for `recursive`, 0.905 for `section` and 0.903 for `fixed`. Our documents have
many tiny sections, and `section` never merges them: its median passage has only 37 tokens, so five
passages carry far less text than with the other strategies. The differences are also small compared
with the uncertainty of 68 questions. We kept `section` because its citations point to one section
and never mix two. If you care about the last point of recall, test your own documents.

Code: [`ingestion/chunking.py`](backend/src/nexus_rag/ingestion/chunking.py).

## BM25

BM25 is the classic keyword ranking function:

$$\sum_{t \in q} \text{IDF}(t) \cdot \frac{f(t,d)\,(k_1 + 1)}{f(t,d) + k_1\left(1 - b + b\,\frac{|d|}{\text{avgdl}}\right)}$$

- **IDF** makes rare words count more. "E-2041" says more about a question than "error".
- **Saturation** (`k1` = 1.2): the tenth occurrence of a word adds much less than the second.
- **Length normalization** (`b` = 0.75): long passages contain more words by chance.

BM25 finds what embeddings blur: part numbers, error codes, names. In our lexical questions, BM25
ranked the right passage first every time (MRR 1.000, dense 0.780). With paraphrases it was the
other way round (0.495, dense 0.766).

**Implementation.** Each passage becomes a sparse vector of saturated, length-normalized term
weights. Production multiplies each weight by the IDF computed from the caller's visible passages.
Qdrant applies collection-wide IDF in the synthetic evaluator, where all passages are visible. Both
use a fixed `avgdl` of 120 terms.

Code: [`retrieval/bm25.py`](backend/src/nexus_rag/retrieval/bm25.py).

## Hybrid retrieval

Dense and keyword search fail on different questions, so running both and merging the results should
be more robust. Often it is, but not automatically.

**What we measured.** Hybrid search *without* reranking was not better than dense search alone
with our default chunking (nDCG@10 0.785 against 0.834; the confidence interval of the difference
includes zero). On paraphrased questions, weak BM25 results pushed good dense results down. With the
three other chunking strategies, hybrid was slightly ahead. With a reranker behind it, hybrid had the
best average, because then only the *set* of candidates matters, not their order.

The lesson is to measure before adding a component, and to judge it within the complete pipeline.

## Reciprocal rank fusion

Cosine similarities and BM25 scores live on different scales, so adding them makes no sense.
Reciprocal rank fusion ignores the scores and uses only the ranks:

$$\text{RRF}(d) = \sum_{r \in \text{rankings}} \frac{w_r}{k + \text{rank}_r(d)}$$

With `k` = 60, rank 1 gives 1/61 and rank 10 gives 1/70. A large `k` flattens the curve, so being
found by both methods counts more than being first in one of them.

Example: passage A is 1st in dense and missing in BM25: 1/61 = 0.0164. Passage B is 3rd in both:
2/63 = 0.0317. B wins.

The strength is also the weakness. RRF needs no tuning, but it throws away how *much* better the
first result was than the second.

Code: [`retrieval/fusion.py`](backend/src/nexus_rag/retrieval/fusion.py).

## Reranking

An embedding model (bi-encoder) encodes question and passage separately. That is what makes an index
possible, but the two never "see" each other. A **cross-encoder** reads both together and judges the
pair. This is more accurate and much slower, because nothing can be computed in advance. Hence two
stages: cheap search finds 30 candidates, the cross-encoder sorts them.

**What we measured.** Reranking hybrid results raised MRR@10 from 0.731 to 0.889 and the median
latency from 37 to 487 ms. Half as many candidates (15) cost 314 ms with no measurable loss on this
small corpus. A bigger corpus needs more candidates.

**It is not a judge of truth.** We first used the reranker's score to decide whether the evidence is
sufficient. That refused a quarter of the answerable test questions: for correct but paraphrased
passages the score was often close to zero, while unanswerable questions about an existing topic
scored up to 0.99. It measures "looks like an answer to this question". Use it for order, not as a
probability.

**Batch size matters.** Passages in a batch are padded to the longest one. On our CPU, batches of 8
with 8 threads took 435 ms for 30 passages; batches of 32 with 20 threads took 974 ms.

Code: [`retrieval/rerank.py`](backend/src/nexus_rag/retrieval/rerank.py).

## Context construction

Choosing the passages is only half of the job. [`generation/context.py`](backend/src/nexus_rag/generation/context.py)
and [`prompts.py`](backend/src/nexus_rag/generation/prompts.py) then do this:

1. **Remove duplicates.** Overlap and re-uploaded texts would waste budget.
2. **Respect a token budget.** Passages are added by rank. If one does not fit, a smaller one after
   it may. Tokens are estimated without a tokenizer, because every provider has a different one.
   The estimate is 6% too high on average, which is the safe direction.
3. **Label and delimit.** Each passage gets a number, its source and delimiters with a random value.
4. **Ask for citations** by number, and for a fixed marker if the passages do not contain the answer.

Afterwards the code checks the citations. Numbers without a passage are removed, so a citation
always leads to text that the model actually received. That proves where a claim *could* come from,
not that the passage supports it.

For follow-up questions ("And in Spain?") the model first rewrites the question so that it can be
understood alone. Searching for "And in Spain?" would find nothing useful.

## RAG evaluation

Evaluate retrieval and answers separately, otherwise you cannot tell which part to fix.

**Retrieval metrics**

| Metric | Question it answers |
|---|---|
| Recall@K | How much of the required evidence is in the first K results? |
| Precision@K | How many of the first K results are relevant? |
| MRR | How early does the first relevant result appear? |
| nDCG@K | How good is the whole order, with early positions counting more? |

Recall matters most, because the model cannot use what was not retrieved. Precision@5 looks poor
here (about 0.2), but with one relevant passage per question, 0.2 is the maximum.

**Labels.** Our questions are labelled with verbatim quotes from the documents instead of chunk ids.
Chunk ids change with every chunking experiment, quotes do not.

**Uncertainty.** With 68 questions, one question moves a metric by 1.5 points. The report contains
bootstrap confidence intervals and *paired* differences: both strategies answer the same questions,
so comparing question by question removes the variance of question difficulty. Of all our
alternatives, only hybrid search with reranking was better than dense search with an interval that
excludes zero, and only for MRR.

**Separate tuning from testing.** Thresholds are chosen on the development split and judged on the
test split.

**Read the answers, not only the averages.** We tried to make a small model cite its sources by
repeating the rule after the question. One version scored best on average, yet 12 of its answers
contained our example sentence. Another made the model reply with just `[1]`. Both are described in
[BENCHMARKS.md](BENCHMARKS.md#reminding-the-model-of-the-rules), and neither was kept.

**Answers.** The evaluation measures correctness by expected strings, refusals, valid citations, and
lexical support as a rough proxy for faithfulness. An optional language model judge rates
faithfulness and relevance. Judges have biases of their own, such as preferring long answers, so
check a sample by hand before trusting them.

Code: [`evaluation/`](backend/src/nexus_rag/evaluation), data: [`eval/`](eval).

## Security considerations

A RAG system adds two problems to those of every web application.

**Retrieval can bypass access rules.** A document may be forbidden in the interface, yet its text can
appear in an answer. The rights must be part of the search itself. Nexus RAG checks membership
first, filters in the index, and checks every result again in PostgreSQL. We removed each of these
checks on purpose to confirm that a test fails.

**Documents can contain instructions.** A model cannot reliably separate data from commands, so a
document with "ignore previous instructions" is an attack by whoever wrote it. Delimiters and a clear
system prompt reduce the risk, but do not remove it. The more important question is what a
successful attack can do. Here the model has no tools and no secrets, and the interface loads no
images or links from answers, so the result is a wrong answer and not a data leak.

Less obvious points:

- Users may enter the address of a model server. Without a check, the server could be used to reach
  internal systems (SSRF). Redirects have to be blocked as well: both official SDKs follow them by
  default, which a test in this project uncovered.
- A stored API key must not be sent to an address that was changed later.
- Small archives can unpack to gigabytes. DOCX files are ZIP archives.

[SECURITY.md](SECURITY.md) lists all controls and the known gaps.

## Technical interview questions

**Why RAG instead of fine-tuning?**
Fine-tuning changes behaviour and style. It is an unreliable way to store facts, cannot cite, cannot
respect access rights per user, and needs a new training run for every changed document. RAG handles
all of these. They can be combined.

**With context windows of a million tokens, why retrieve at all?**
Cost and latency grow with every token, for every question. Most document collections are still
larger than any window, access rights need a selection anyway, and models tend to use information
in very long contexts less reliably. For a handful of documents, putting everything into the prompt
is a legitimate and simpler solution.

**A user reports a wrong answer. How do you debug it?**
Follow the pipeline. Is the text in the passages (parsing, chunking)? Is the passage among the
candidates (search)? Did it survive fusion and reranking? Was it in the context (budget)? If yes to
all, it is a prompt or model problem. Then add the question to the evaluation dataset.

**Why is a cross-encoder more accurate, and why not use it for everything?**
It sees question and passage together, so it can relate single words to each other. It needs one
model run per pair. For a million passages that means a million runs per question.

**Why RRF rather than a weighted sum of scores?**
The scores have different scales and distributions. Normalizing them per query is sensitive to
outliers. Ranks need no calibration. With enough labelled data, a tuned combination or a learned
ranker can beat RRF.

**How do you keep a vector index consistent with a database?**
There is no common transaction, so choose one source of truth and order the writes. Here: write new
vectors, switch the version in PostgreSQL, delete old vectors. Every result is checked against
PostgreSQL. All steps are idempotent, so a retry after a crash is safe.

**What if two workers process the same document?**
Jobs are delivered at least once, so this happens. Chunk ids are derived from document, version and
position, so both write the same data. A job checks before its commit whether its version is still
the current one.

**How would you decide that the evidence is insufficient?**
Off-topic questions can be recognized by a low similarity. The hard case is a question that fits the
topic but whose answer is missing. We found no retrieval score that separates those, so the model
has to decide, and the evaluation measures how often it does so correctly. A separate entailment
model would be the next step.

**How do you choose K?**
Plot recall against K and look where the curve flattens, then check the token budget and whether the
answers suffer from irrelevant passages. With reranking there are two values: many candidates for
recall, few final passages for precision.

**What does nDCG tell you that MRR does not?**
MRR only looks at the first relevant result. nDCG counts all of them and discounts later positions,
which matters when an answer needs several passages.

**Two systems have nDCG 0.90 and 0.88. Which one is better?**
Unknown without the uncertainty. Compare them on the same questions, compute a confidence interval
for the paired difference, and look at which questions changed. Then weigh latency and cost.

**How do you prevent prompt injection?**
You reduce and contain it. Mark data as data, filter obvious attempts, give the model no power it
does not need, check its output, and keep secrets out of its context. Treat the output as untrusted.

**How does multi-tenancy affect the index design?**
One collection per tenant gives strong isolation and simple deletion, but costs memory per
collection. A shared collection with a tenant filter scales to many small tenants, but then
isolation depends on every query setting the filter. This project uses the first.

**Why stream answers, and what makes it harder?**
The first words appear within seconds instead of after the complete answer. In return, errors can
occur after the response has started, so they need an event of their own, and nothing can be
validated before it is shown. We hold back a possible refusal marker and send the validated final
text at the end.

**What would you change for ten million passages?**
Quantize the vectors and keep the originals on disk, use more candidates for the reranker and run it
on a GPU, replace collections per knowledge base with partitions, scale the workers, store files in
object storage, and cache embeddings of frequent questions. And first measure which of these is the
actual bottleneck.
