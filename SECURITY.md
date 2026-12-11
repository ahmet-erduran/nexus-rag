# Security

## Reporting a vulnerability

Please report privately through the repository's "Report a vulnerability" form (GitHub security
advisories) instead of opening an issue. Include the version, steps to reproduce and the impact.

## Assets and attackers

Nexus RAG protects uploaded documents, conversations and provider API keys. It assumes these
attackers: anonymous visitors, signed-in users who try to reach other users' data, authors of
malicious documents, and model providers that return unexpected output. It does not defend against
someone who controls the host, the database or the `.env` file.

## Controls

| Threat | Control | Code | Test |
|---|---|---|---|
| Reading another user's data | Every route resolves the caller's role first. Non-members get 404, so ids cannot be probed | `services/access.py` | `integration/test_isolation.py` |
| Leaks through search | One vector collection per knowledge base; a filter in Qdrant; a second, independent check in PostgreSQL when passages are loaded | `retrieval/store.py`, `services/search.py` | `integration/test_isolation.py` |
| Restricted documents | Visible only to the uploader and the owner, in lists, search, chat and previews | `services/access.py` | `integration/test_isolation.py` |
| Inference from keyword scores | BM25 corpus size, term frequencies and candidates are calculated from the caller's visible indexed passages | `services/search.py`, `retrieval/bm25.py` | `integration/test_isolation.py` |
| Inference from an outdated index | Restricting a document updates the vector index before the database, and fails as a whole if the index is unreachable. Only the owner sees the number of dropped candidates | `routers/documents.py`, `routers/chat.py` | `integration/test_isolation.py` |
| Inference from duplicate files | Shared uploads deduplicate with shared files. Restricted uploads deduplicate with the uploader's own restricted files. Upload limits use the caller's visible count | `routers/documents.py`, migration 0002 | `integration/test_isolation.py` |
| Password guessing | Argon2id, limits per address and per account, same error and effort for unknown accounts | `security/passwords.py`, `routers/auth.py` | `integration/test_api.py` |
| Stolen session | 15-minute access token kept in memory; refresh token in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie, stored only as a hash, rotated on every use. Reuse ends the session family | `routers/auth.py` | `integration/test_api.py` |
| Provider key disclosure | Fernet encryption with key rotation; keys are write-only in the API; a changed provider address drops the stored key | `security/crypto.py`, `routers/model_configs.py` | `integration/test_api.py` |
| Malicious files | Extension and content must agree; limits on size, archive ratio, pages, rows and text length; files are stored under random names and only ever downloaded as attachments | `ingestion/validation.py`, `ingestion/parsers.py` | `unit/test_ingestion.py`, `integration/test_documents.py` |
| Server-side request forgery through provider addresses | Private, loopback, link-local and metadata addresses are refused unless `host:port` is on the operator's allow-list; redirects are not followed | `security/ssrf.py` | `unit/test_security.py` |
| Prompt injection in documents | See below | `generation/prompts.py`, `security/injection.py` | `unit/test_generation.py`, `integration/test_api.py` |
| Cross-site scripting | React renders text only, a lint rule forbids raw HTML, and a strict Content Security Policy blocks inline scripts | `frontend/`, `nginx.conf.template` | `AnswerText.test.tsx` |
| Cross-site request forgery | API calls need a bearer token; the only cookie is `SameSite=Strict` and limited to `/api/v1/auth` | `routers/auth.py` | `integration/test_api.py` |
| Overload | Rate limits per user and endpoint, body size limit before parsing, time limits for jobs and model calls | `security/ratelimit.py`, `api/middleware.py` | `integration/test_services.py` |

## Prompt injection

No known technique fully prevents prompt injection. Nexus RAG therefore limits what a successful
injection can achieve:

1. Passages appear only in the user turn, between delimiters with a random value that the document
   author cannot know. Text imitating the delimiters is neutralized.
2. The system prompt states that passages are data. Hidden HTML and invisible Unicode characters
   are removed during ingestion.
3. A pattern scanner flags suspicious passages. Flagged passages are still used, and the interface
   shows a warning. The scanner catches common phrasing only and is easy to evade.
4. The model has no tools, no network access and no secrets in its prompt. It sees only passages the
   user may read.
5. The interface renders neither links nor images from an answer, so an answer cannot make the
   browser send data elsewhere.

The remaining risk is a wrong or misleading answer. Citations let the reader check it.

## Known limitations

- Registration reveals whether an e-mail address already has an account (status 409). Avoiding this
  needs e-mail verification, which 0.1 does not have. The endpoint is rate limited.
- Stored answers remain in the database. The API hides an answer and its snippets when any tracked
  source becomes inaccessible, and excludes it from model history. Legacy answers without tracked
  source IDs are hidden as well. Earlier copies delivered to clients or providers cannot be revoked.
- The address check resolves a host name before the HTTP client does. An attacker controlling DNS
  could change the answer in between. Restrict outbound traffic with a firewall where this matters.
- There is no audit log, two-factor authentication, password reset or single sign-on.
- Uploaded files and extracted text are not encrypted by the application. Use disk encryption.
- Uploads are not scanned for malware.

## Deployment checklist

- Create secrets with `python scripts/create_env.py` and back up `NEXUS_ENCRYPTION_KEYS`.
- Put a TLS proxy in front, and keep `NEXUS_COOKIE_SECURE=true`.
- The bundled nginx sets `X-Real-IP` from its direct peer. With another proxy in front, all users
  share one address for rate limits until you configure nginx's `real_ip` module for that proxy.
- Set `NEXUS_ALLOW_REGISTRATION=false` once the accounts exist.
- Remove entries you do not need from `NEXUS_LLM_PRIVATE_HOSTS`.
- Rotate encryption keys by putting a new key first in `NEXUS_ENCRYPTION_KEYS` and keeping the old
  one behind it.
