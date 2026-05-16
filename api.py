import os
from fastapi import FastAPI
from pydantic import BaseModel
from classifier import classify_message
from rag import load_docs_from_gcs, build_index, retrieve, generate_response
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()

print("Loading docs and building index...")
docs = load_docs_from_gcs()
index, names, texts = build_index(docs)
print("Ready!")

SENTIMENT_MAP = {
    "frustrated": "NEGATIVE",
    "angry": "NEGATIVE",
    "urgent": "NEGATIVE",
    "neutral": "NEUTRAL",
    "satisfied": "POSITIVE"
}

class MessageRequest(BaseModel):
    message: str
    ticket_id: str = "unknown"

@app.post("/classify")
def classify(req: MessageRequest):
    classification = classify_message(req.message)
    retrieved = retrieve(req.message, index, names, texts)
    draft = generate_response(req.message, classification, retrieved)

    return {
        "ticket_id": req.ticket_id,
        "intent": classification["intent"].upper(),
        "sentiment": SENTIMENT_MAP.get(classification["sentiment"], "NEUTRAL"),
        "priority": classification["priority"],
        "confidence": classification["confidence"],
        "reasoning": classification["reasoning"],
        "retrieved_docs": [d["name"] for d in retrieved],
        "draft_response": draft
    }

@app.get("/health")
def health():
    return {"status": "ok"}
