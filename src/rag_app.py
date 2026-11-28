import os
import json
import urllib.request
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from azure.identity import DefaultAzureCredential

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

app = FastAPI(title="Azure Enterprise RAG Knowledge Platform", version="1.0.0")

class AskRequest(BaseModel):
    question: str
    top_k: int = 3

@app.post("/ask")
def ask_knowledge_base(req: AskRequest):
    try:
        chunks = hybrid_search(req.question, top_k=req.top_k)
        result = generate_grounded_answer(req.question, chunks)
        return {"query": req.question, "retrieved_chunks": len(chunks), **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    # Test 1: Question answerable from runbooks (uses semantic synonyms, not exact keywords!)
    q1 = "Our Kubernetes container keeps restarting because it ran out of RAM. What should we do?"
    print(f"\n--- TEST 1 (Grounded Query): {q1} ---")
    c1 = hybrid_search(q1, top_k=2)
    print(json.dumps(generate_grounded_answer(q1, c1), indent=2))

    # Test 2: Out-of-scope question (proves anti-hallucination grounding works!)
    q2 = "What is the company dress code policy for Fridays?"
    print(f"\n--- TEST 2 (Anti-Hallucination Check): {q2} ---")
    c2 = hybrid_search(q2, top_k=2)
    print(json.dumps(generate_grounded_answer(q2, c2), indent=2))