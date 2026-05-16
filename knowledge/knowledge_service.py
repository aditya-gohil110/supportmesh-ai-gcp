import os
import faiss
import numpy as np
import requests
from fastapi import FastAPI
from pydantic import BaseModel
from google import genai
from google.cloud import storage, firestore
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()
PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
client = genai.Client(vertexai=True, project=PROJECT, location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-east4"))
db = firestore.Client(project=PROJECT)
BUCKET = "supportmesh-knowledge-base"
EMBED_MODEL = "text-embedding-005"
RESOLUTION_URL = "https://supportmesh-resolution-70006858305.us-central1.run.app/process"

def load_docs():
    storage_client = storage.Client(project=PROJECT)
    bucket = storage_client.bucket(BUCKET)
    docs = {}
    for blob in bucket.list_blobs():
        if blob.name.endswith(".txt"):
            docs[blob.name] = blob.download_as_text()
    return docs

def embed_text(text: str) -> list:
    response = client.models.embed_content(model=EMBED_MODEL, contents=text)
    return response.embeddings[0].values

def build_index(docs: dict):
    names = list(docs.keys())
    texts = list(docs.values())
    embeddings = [embed_text(t) for t in texts]
    dim = len(embeddings[0])
    index = faiss.IndexFlatL2(dim)
    index.add(np.array(embeddings, dtype="float32"))
    return index, names, texts

def retrieve(query: str, index, names, texts, top_k=2):
    query_vec = np.array([embed_text(query)], dtype="float32")
    _, indices = index.search(query_vec, top_k)
    return [{"name": names[i], "content": texts[i]} for i in indices[0]]

print("Loading knowledge base...")
docs = load_docs()
index, names, texts = build_index(docs)
print(f"Ready with {len(docs)} docs")

class ProcessRequest(BaseModel):
    ticket_id: str
    message: str
    classification: dict

@app.post("/process")
def process(req: ProcessRequest):
    retrieved = retrieve(req.message, index, names, texts)
    doc_names = [d["name"] for d in retrieved]

    db.collection("tickets").document(req.ticket_id).set({
        "retrieved_docs": doc_names,
        "status": "knowledge_complete"
    }, merge=True)

    try:
        requests.post(RESOLUTION_URL, json={
            "ticket_id": req.ticket_id,
            "message": req.message,
            "classification": req.classification,
            "retrieved_docs": retrieved
        }, timeout=120)
    except Exception as e:
        print(f"Resolution node call failed: {e}")

    return {"status": "ok"}

@app.get("/health")
def health():
    return {"status": "ok", "node": "knowledge"}
