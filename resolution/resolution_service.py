import os
from fastapi import FastAPI
from pydantic import BaseModel
from google import genai
from google.cloud import firestore
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()
PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
client = genai.Client(vertexai=True, project=PROJECT, location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-east4"))
db = firestore.Client(project=PROJECT)
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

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
    response = client.models.generate_content(model=MODEL, contents=prompt)
    return response.text.strip()

class ProcessRequest(BaseModel):
    ticket_id: str
    message: str
    classification: dict
    retrieved_docs: list

@app.post("/process")
def process(req: ProcessRequest):
    draft = generate_response(req.message, req.classification, req.retrieved_docs)
    doc_names = [d["name"] for d in req.retrieved_docs]

    db.collection("tickets").document(req.ticket_id).set({
        "draft_response": draft,
        "retrieved_docs": doc_names,
        "status": "complete"
    }, merge=True)

    return {"status": "ok"}

@app.get("/health")
def health():
    return {"status": "ok", "node": "resolution"}
