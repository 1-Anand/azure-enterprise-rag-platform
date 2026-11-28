import os
import json
import urllib.request
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from azure.identity import DefaultAzureCredential
from fastapi import FastAPI, HTTPException, UploadFile, File
try:
    from src.safety_and_nlp import (
        screen_prompt_shields,
        redact_pii_and_analyze_sentiment,
        transcribe_wav_audio,
    )
except ImportError:
    from safety_and_nlp import (
        screen_prompt_shields,
        redact_pii_and_analyze_sentiment,
        transcribe_wav_audio,
    )

load_dotenv()

SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT").rstrip("/")
SEARCH_KEY = os.getenv("AZURE_SEARCH_KEY")
INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX", "enterprise-runbooks-idx")

AOAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT").rstrip("/")
AOAI_KEY = os.getenv("AZURE_OPENAI_KEY")
EMBED_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small")
CHAT_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-5-mini")

def get_aoai_headers() -> dict:
    headers = {"Content-Type": "application/json"}
    if AOAI_KEY:
        headers["api-key"] = AOAI_KEY
    else:
        token = DefaultAzureCredential().get_token("https://cognitiveservices.azure.com/.default").token
        headers["Authorization"] = f"Bearer {token}"
    return headers

def embed_query(question: str) -> list[float]:
    url = f"{AOAI_ENDPOINT}/openai/deployments/{EMBED_DEPLOYMENT}/embeddings?api-version=2024-10-21"
    req = urllib.request.Request(
        url,
        data=json.dumps({"input": question}).encode("utf-8"),
        headers=get_aoai_headers(),
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))["data"][0]["embedding"]

def hybrid_search(question: str, top_k: int = 3) -> list[dict]:
    """Runs simultaneous Keyword (BM25) + Vector (HNSW) Hybrid Search in Azure AI Search."""
    query_vector = embed_query(question)
    url = f"{SEARCH_ENDPOINT}/indexes/{INDEX_NAME}/docs/search?api-version=2024-07-01"
    payload = {
        "search": question,
        "select": "id,title,category,content",
        "top": top_k,
        "vectorQueries": [
            {
                "kind": "vector",
                "vector": query_vector,
                "fields": "contentVector",
                "k": top_k
            }
        ]
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "api-key": SEARCH_KEY},
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data.get("value", [])

def generate_grounded_answer(question: str, chunks: list[dict]) -> dict:
    """Grounds gpt-5-mini strictly on retrieved Azure AI Search chunks with mandatory citations."""
    context_text = "\n\n".join(
        f"[{c['id']}] ({c['title']}): {c['content']}" for c in chunks
    )
    system_prompt = (
        "You are an Enterprise Platform Engineering Assistant. "
        "Answer the user's question STRICTLY using the provided runbook context below. "
        "Cite the exact source ID (e.g., [rb-aks-001]) for every claim. "
        "If the context does not contain the answer, reply: "
        "'I do not have enough grounded runbook information to answer that.' "
        "Return valid JSON with keys: answer, citations (list of source IDs), grounded (boolean)."
    )
    url = f"{AOAI_ENDPOINT}/openai/deployments/{CHAT_DEPLOYMENT}/chat/completions?api-version=2025-01-01-preview"
    payload = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Context:\n{context_text}\n\nQuestion: {question}"}
        ],
        "response_format": {"type": "json_object"}
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=get_aoai_headers(),
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        content = json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"]
        return json.loads(content)

app = FastAPI(title="Azure Enterprise RAG Knowledge Platform", version="1.1.0")

class AskRequest(BaseModel):
    question: str
    top_k: int = 3

@app.get("/health")
def health():
    return {"status": "healthy", "service": "azure-enterprise-rag-platform"}

@app.post("/ask")
def ask_knowledge_base(req: AskRequest):
    try:
        # 1. Guardrail: Block direct jailbreak attacks before querying Search or LLM
        shield = screen_prompt_shields(req.question)
        if shield["attack_detected"]:
            raise HTTPException(
                status_code=400,
                detail="Blocked by AI Guardrails: Potential prompt injection detected."
            )

        # 2. Privacy: Redact PII from user query before embedding/LLM inference
        nlp = redact_pii_and_analyze_sentiment(req.question)
        safe_question = nlp["redacted_text"]

        # 3. Hybrid Vector + Keyword Retrieval
        chunks = hybrid_search(safe_question, top_k=req.top_k)

        # 4. Guardrail: Screen retrieved chunks for indirect document prompt injection
        doc_shield = screen_prompt_shields("", documents=[c["content"] for c in chunks])
        if doc_shield["attack_detected"]:
            raise HTTPException(
                status_code=400,
                detail="Blocked by AI Guardrails: Indirect prompt injection detected in retrieved context."
            )

        result = generate_grounded_answer(safe_question, chunks)
        return {
            "query": safe_question,
            "sentiment": nlp["sentiment"],
            "retrieved_chunks": len(chunks),
            **result
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/analyze-audio")
async def analyze_audio(file: UploadFile = File(...)):
    """Transcribes uploaded 16kHz WAV audio, masks PII, and evaluates customer sentiment."""
    try:
        wav_bytes = await file.read()
        transcript = transcribe_wav_audio(wav_bytes)
        nlp = redact_pii_and_analyze_sentiment(transcript)
        return {
            "redacted_transcript": nlp["redacted_text"],
            "pii_entities_detected": len(nlp.get("pii_entities_found", [])),
            "sentiment": nlp["sentiment"],
            "confidence_scores": nlp.get("confidence_scores", {})
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))