import os
import json
import faiss
import numpy as np
from google import genai
from google.cloud import storage
from dotenv import load_dotenv

load_dotenv()

client = genai.Client(
    vertexai=True,
    project=os.getenv("GOOGLE_CLOUD_PROJECT"),
    location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-east4")
)

BUCKET_NAME = "supportmesh-knowledge-base"
EMBED_MODEL = "text-embedding-005"
GEN_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

def load_docs_from_gcs():
    storage_client = storage.Client(project=os.getenv("GOOGLE_CLOUD_PROJECT"))
    bucket = storage_client.bucket(BUCKET_NAME)
    blobs = bucket.list_blobs()
    docs = {}
    for blob in blobs:
        if blob.name.endswith(".txt"):
            docs[blob.name] = blob.download_as_text()
    print(f"Loaded {len(docs)} docs from GCS: {list(docs.keys())}")
    return docs

def embed_text(text: str) -> list:
    response = client.models.embed_content(
        model=EMBED_MODEL,
        contents=text
    )
    return response.embeddings[0].values

def build_index(docs: dict):
    names = list(docs.keys())
    texts = list(docs.values())
    embeddings = [embed_text(t) for t in texts]
    dim = len(embeddings[0])
    index = faiss.IndexFlatL2(dim)
    matrix = np.array(embeddings, dtype="float32")
    index.add(matrix)
    return index, names, texts

def retrieve(query: str, index, names: list, texts: list, top_k=2):
    query_vec = np.array([embed_text(query)], dtype="float32")
    _, indices = index.search(query_vec, top_k)
    results = []
    for i in indices[0]:
        results.append({"name": names[i], "content": texts[i]})
    return results

def generate_response(message: str, classification: dict, retrieved_docs: list) -> str:
    docs_text = "\n\n".join([f"[{d['name']}]\n{d['content']}" for d in retrieved_docs])
    prompt = (
        "You are a helpful airline customer support agent.\n\n"
        "Using the policy documents below, write a professional and empathetic "
        "response to the customer message. Be specific and reference actual policy details.\n\n"
        f"Customer message: {message}\n\n"
        f"Classification: intent={classification.get('intent')}, "
        f"sentiment={classification.get('sentiment')}, "
        f"priority={classification.get('priority')}\n\n"
        f"Relevant policy documents:\n{docs_text}\n\n"
        "Write a response that directly addresses the customer's issue. "
        "Be concise (3-4 sentences), empathetic, and include specific policy details."
    )
    response = client.models.generate_content(model=GEN_MODEL, contents=prompt)
    return response.text.strip()

if __name__ == "__main__":
    print("Loading docs from GCS...")
    docs = load_docs_from_gcs()
    
    print("Building vector index...")
    index, names, texts = build_index(docs)
    
    test_message = "my flight was cancelled and I want a full refund immediately"
    test_classification = {
        "intent": "refund_request",
        "sentiment": "urgent",
        "priority": "HIGH"
    }
    
    print(f"\nQuery: {test_message}")
    retrieved = retrieve(test_message, index, names, texts)
    print(f"Retrieved docs: {[d['name'] for d in retrieved]}")
    
    response = generate_response(test_message, test_classification, retrieved)
    print(f"\nDraft response:\n{response}")
