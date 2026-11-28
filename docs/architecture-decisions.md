# Architectural Decision Records (ADR)

## ADR-001: Hybrid Search (BM25 + HNSW Vector) with Reciprocal Rank Fusion
- **Context:** Pure keyword search misses semantic synonyms (e.g., "out of RAM" vs. "OOMKilled"), while pure vector search can miss exact error codes or policy IDs.
- **Decision:** Configure Azure AI Search (`2024-07-01`) with a 1,536-dimensional `Collection(Edm.Single)` HNSW cosine vector profile (`text-embedding-3-small`) and execute parallel keyword + vector queries merged via Reciprocal Rank Fusion (RRF).

## ADR-002: Sliding-Window Text Chunking with Overlap
- **Context:** Hard fixed-length splits sever policy clauses and sentences across boundaries, degrading retrieval recall.
- **Decision:** Split ingested Blob documents into 500-character chunks with a 100-character sliding overlap, sanitizing document keys to meet Azure AI Search key constraints.

## ADR-003: Multi-Scope Entra ID Authentication (Zero Storage & OpenAI Keys)
- **Context:** Storing static Storage Account keys or Azure OpenAI keys increases credential-leak risk and violates enterprise Zero-Trust baselines.
- **Decision:** Disable shared-key auth (`shared_access_key_enabled = false`, `local_auth_enabled = false`) and acquire scoped OAuth2 tokens via `DefaultAzureCredential` (`Storage Blob Data Reader` for `https://storage.azure.com/.default`; `Cognitive Services OpenAI User` for `https://cognitiveservices.azure.com/.default`).

## ADR-004: Strict Grounding & Anti-Hallucination Policy
- **Context:** Unconstrained LLMs fabricate policy answers when internal documentation is missing.
- **Decision:** Enforce structured JSON responses (`grounded`, `citations`, `answer`) instructing `gpt-5-mini` to cite exact chunk IDs and explicitly refuse out-of-scope queries.

## ADR-005: Defense-in-Depth AI Guardrails & PII Sanitization
- **Context:** RAG platforms face two critical enterprise risks: prompt injection (both direct user jailbreaks and indirect attacks hidden in retrieved documents) and inadvertent PII leakage into embeddings or LLM prompts.
- **Decision:** Enforce synchronous **Azure AI Content Safety Prompt Shields** on both incoming queries and retrieved context chunks, and redact PII via **Azure AI Language** before LLM inference or audio transcript storage.