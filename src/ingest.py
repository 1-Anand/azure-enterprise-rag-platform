import os
import re
import json
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential

load_dotenv()

STORAGE_URL = os.getenv("AZURE_STORAGE_ACCOUNT_URL", "").rstrip("/")
CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER", "knowledge-docs")

SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT", "").rstrip("/")
SEARCH_KEY = os.getenv("AZURE_SEARCH_KEY")
INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX", "enterprise-runbooks-idx")

AOAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT", "").rstrip("/")
AOAI_KEY = os.getenv("AZURE_OPENAI_KEY")
EMBED_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small")

credential = DefaultAzureCredential()

def get_storage_headers() -> dict:
    """Fetches a short-lived Entra ID Bearer token scoped strictly to Azure Storage."""
    token = credential.get_token("https://storage.azure.com/.default").token
    return {
        "Authorization": f"Bearer {token}",
        "x-ms-version": "2020-10-02"
    }

def get_aoai_headers() -> dict:
    headers = {"Content-Type": "application/json"}
    if AOAI_KEY:
        headers["api-key"] = AOAI_KEY
    else:
        token = credential.get_token("https://cognitiveservices.azure.com/.default").token
        headers["Authorization"] = f"Bearer {token}"
    return headers

def list_and_download_blobs() -> list[dict]:
    """Lists all .txt and .md blobs in the container and downloads their text content."""
    list_url = f"{STORAGE_URL}/{CONTAINER_NAME}?restype=container&comp=list"
    req = urllib.request.Request(list_url, headers=get_storage_headers(), method="GET")
    with urllib.request.urlopen(req) as resp:
        xml_data = resp.read()

    root = ET.fromstring(xml_data)
    documents = []
    for blob in root.findall(".//Blob"):
        name = blob.find("Name").text
        if not name.lower().endswith((".txt", ".md")):
            print(f"Skipping non-text blob: {name}")
            continue

        encoded_name = urllib.parse.quote(name)
        blob_url = f"{STORAGE_URL}/{CONTAINER_NAME}/{encoded_name}"
        b_req = urllib.request.Request(blob_url, headers=get_storage_headers(), method="GET")
        with urllib.request.urlopen(b_req) as b_resp:
            text = b_resp.read().decode("utf-8", errors="ignore").strip()

        if text:
            documents.append({"filename": name, "content": text})
            print(f"Downloaded blob: {name} ({len(text)} chars)")
    return documents

def chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> list[str]:
    """Splits text into sliding-window chunks with overlap to preserve context across boundaries."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start += (chunk_size - overlap)
    return chunks

def sanitize_key(raw_key: str) -> str:
    """Azure AI Search keys only allow letters, digits, dashes, and underscores."""
    return re.sub(r"[^a-zA-Z0-9_-]", "-", raw_key)

def generate_embedding(text: str) -> list[float]:
    url = f"{AOAI_ENDPOINT}/openai/deployments/{EMBED_DEPLOYMENT}/embeddings?api-version=2024-10-21"
    req = urllib.request.Request(
        url,
        data=json.dumps({"input": text}).encode("utf-8"),
        headers=get_aoai_headers(),
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))["data"][0]["embedding"]

def create_vector_index():
    url = f"{SEARCH_ENDPOINT}/indexes/{INDEX_NAME}?api-version=2024-07-01"
    schema = {
        "name": INDEX_NAME,
        "fields": [
            {"name": "id", "type": "Edm.String", "key": True, "filterable": True},
            {"name": "title", "type": "Edm.String", "searchable": True},
            {"name": "category", "type": "Edm.String", "filterable": True, "facetable": True},
            {"name": "content", "type": "Edm.String", "searchable": True},
            {
                "name": "contentVector",
                "type": "Collection(Edm.Single)",
                "searchable": True,
                "dimensions": 1536,
                "vectorSearchProfile": "hnsw-cosine-profile"
            }
        ],
        "vectorSearch": {
            "algorithms": [
                {
                    "name": "hnsw-algo",
                    "kind": "hnsw",
                    "hnswParameters": {"metric": "cosine", "m": 4, "efConstruction": 400, "efSearch": 500}
                }
            ],
            "profiles": [
                {"name": "hnsw-cosine-profile", "algorithm": "hnsw-algo"}
            ]
        }
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(schema).encode("utf-8"),
        headers={"Content-Type": "application/json", "api-key": SEARCH_KEY},
        method="PUT"
    )
    with urllib.request.urlopen(req) as resp:
        print(f"Index '{INDEX_NAME}' ready (HTTP {resp.status}).")

def ingest_from_blob_storage():
    blobs = list_and_download_blobs()
    if not blobs:
        print("No .txt or .md files found in container. Upload a file to knowledge-docs and retry.")
        return

    docs_to_upload = []
    for doc in blobs:
        chunks = chunk_text(doc["content"], chunk_size=500, overlap=100)
        for idx, chunk in enumerate(chunks):
            doc_id = sanitize_key(f"{doc['filename']}-chunk-{idx}")
            print(f"Embedding {doc_id} ({len(chunk)} chars)...")
            vector = generate_embedding(f"{doc['filename']}\n{chunk}")
            docs_to_upload.append({
                "@search.action": "mergeOrUpload",
                "id": doc_id,
                "title": doc["filename"],
                "category": "blob-knowledge",
                "content": chunk,
                "contentVector": vector
            })

    url = f"{SEARCH_ENDPOINT}/indexes/{INDEX_NAME}/docs/index?api-version=2024-07-01"
    req = urllib.request.Request(
        url,
        data=json.dumps({"value": docs_to_upload}).encode("utf-8"),
        headers={"Content-Type": "application/json", "api-key": SEARCH_KEY},
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        result = json.loads(resp.read().decode("utf-8"))
        print(f"Uploaded {len(result.get('value', []))} real Blob chunks to '{INDEX_NAME}'.")

if __name__ == "__main__":
    create_vector_index()
    ingest_from_blob_storage()