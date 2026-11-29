# Azure Enterprise RAG Knowledge Platform

[![Azure](https://img.shields.io/badge/Azure-AI_Search_%7C_OpenAI_%7C_Blob-0078D4?logo=microsoftazure)](https://azure.microsoft.com/)
[![IaC](https://img.shields.io/badge/IaC-Terraform_1.9+-7B42BC?logo=terraform)](https://www.terraform.io/)
[![Python](https://img.shields.io/badge/Python-3.12_%7C_FastAPI-3776AB?logo=python)](https://fastapi.tiangolo.com/)
[![Auth](https://img.shields.io/badge/Auth-Entra_ID_RBAC-2ea44f)](https://learn.microsoft.com/entra/identity/)

An enterprise **Retrieval-Augmented Generation (RAG)** platform built on **Azure Blob Storage**, **Azure AI Search (Foundry IQ)**, and **Azure OpenAI (`text-embedding-3-small` + `gpt-5-mini`)**, featuring **Hybrid BM25 + HNSW Vector Search**, **sliding-window chunking**, **zero-key Entra ID authentication**, and **strict source-cited anti-hallucination grounding**.

## Architecture

### End-to-End Platform Architecture
*Full production architecture: ingestion, Content Safety Prompt Shields, Language PII/Sentiment, Speech STT (`/analyze-audio`), AKS + KEDA scaling, and standalone Agent CLI.*

<p align="center">
  <img src="docs/images/architecture.gif" alt="Azure Enterprise RAG Platform Architecture" width="100%" />
</p>

---

### Core RAG Retrieval Flow (Step-by-Step)
*Focused view of the core `ingest.py` → Azure AI Search (Hybrid BM25 + HNSW) → `gpt-5-mini` grounded citation pipeline.*

```mermaid
flowchart TD
    Blob["Azure Blob Storage<br/>knowledge-docs Container"] -->|Entra ID: Storage Blob Data Reader| Ingest["Ingestion Pipeline<br/>Sliding-Window Chunking 500/100"]
    Ingest -->|Entra ID: Cognitive Services OpenAI User| Embed["Azure OpenAI<br/>text-embedding-3-small 1536-dim"]
    Embed -->|Vectorized Chunks| Search["Azure AI Search<br/>HNSW Cosine + BM25 Index"]
    Client["Client / OpenAPI Swagger UI"] -->|POST /ask| API["FastAPI RAG Service"]
    API -->|Hybrid Query + RRF| Search
    Search -->|Top-K Grounded Chunks| API
    API -->|Grounded Prompt + Context| LLM["Azure OpenAI<br/>gpt-5-mini"]
    LLM -->|JSON Answer + Chunk Citations| Client
```

## Key Engineering Highlights

- **Hybrid Vector + Keyword Retrieval:** Combines BM25 lexical matching and 1,536-dimensional HNSW cosine similarity via Reciprocal Rank Fusion (RRF).
- **Passwordless Multi-Service Auth:** Uses `DefaultAzureCredential` with separate least-privilege OAuth2 scopes for Azure Storage and Azure OpenAI.
- **Anti-Hallucination Enforcement:** Returns structured JSON (`answer`, `citations`, `grounded`) and explicitly refuses out-of-scope questions.
- **Modular Terraform IaC:** Provisions TLS 1.2 private Blob Storage (`shared_access_key_enabled = false`) and Azure AI Search (`infra/terraform/`).

See [docs/architecture-decisions.md](docs/architecture-decisions.md) for detailed design rationales.
