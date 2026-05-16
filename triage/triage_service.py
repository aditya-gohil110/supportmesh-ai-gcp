import os
import json
import requests
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
from google import genai
from google.cloud import firestore
from dotenv import load_dotenv
import uuid
from datetime import datetime

load_dotenv()

app = FastAPI()
PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
client = genai.Client(vertexai=True, project=PROJECT, location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-east4"))
db = firestore.Client(project=PROJECT)
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
KNOWLEDGE_URL = "https://supportmesh-knowledge-70006858305.us-central1.run.app/process"

def classify_message(message: str) -> dict:
    prompt = (
        "You are an airline customer support AI classifier.\n\n"
        "Analyze this customer message and return ONLY a JSON object with these fields:\n"
        "- intent: one of [FLIGHT_DELAY, CANCELLATION, REFUND_REQUEST, BAGGAGE_ISSUE, BOOKING_CHANGE, GENERAL_COMPLAINT, COMPLIMENT, OTHER]\n"
        "- sentiment: one of [POSITIVE, NEUTRAL, NEGATIVE]\n"
        "- priority: one of [HIGH, MEDIUM, LOW]\n"
        "- confidence: a float between 0 and 1\n"
        "- reasoning: one sentence explaining your classification\n\n"
        f'Customer message: "{message}"\n\n'
        "Return only valid JSON, no explanation, no markdown."
    )
    response = client.models.generate_content(model=MODEL, contents=prompt)
    text = response.text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    return json.loads(text.strip())

def call_knowledge_node(ticket_id: str, message: str, classification: dict):
    try:
        requests.post(KNOWLEDGE_URL, json={
            "ticket_id": ticket_id,
            "message": message,
            "classification": classification
        }, timeout=120)
    except Exception as e:
        print(f"Knowledge node call failed: {e}")

class MessageRequest(BaseModel):
    message: str
    ticket_id: str = None

@app.post("/classify")
def classify(req: MessageRequest, background_tasks: BackgroundTasks):
    ticket_id = req.ticket_id or f"TKT-{uuid.uuid4().hex[:8].upper()}"
    classification = classify_message(req.message)

    db.collection("tickets").document(ticket_id).set({
        "ticket_id": ticket_id,
        "message": req.message,
        "intent": classification["intent"],
        "sentiment": classification["sentiment"],
        "priority": classification["priority"],
        "confidence": classification["confidence"],
        "reasoning": classification["reasoning"],
        "status": "processing",
        "created_at": datetime.utcnow().isoformat()
    })

    background_tasks.add_task(call_knowledge_node, ticket_id, req.message, classification)

    return {
        "ticket_id": ticket_id,
        "intent": classification["intent"],
        "sentiment": classification["sentiment"],
        "priority": classification["priority"],
        "confidence": classification["confidence"],
        "reasoning": classification["reasoning"],
        "status": "processing"
    }

@app.get("/result/{ticket_id}")
def get_result(ticket_id: str):
    doc = db.collection("tickets").document(ticket_id).get()
    if not doc.exists:
        return {"status": "not_found"}
    return doc.to_dict()

@app.get("/health")
def health():
    return {"status": "ok", "node": "triage"}

import sys
sys.path.insert(0, '/app')
from ledger import write_to_ledger

class LogRequest(BaseModel):
    ticket_id: str
    action: str
    intent: str = "UNKNOWN"
    confidence: float = 0.0
    decision: str = "unknown"
    agent: str = "unknown"

@app.post("/log")
def log_decision(req: LogRequest):
    txn = write_to_ledger({
        "action": req.action,
        "ticket_id": req.ticket_id,
        "intent": req.intent,
        "confidence": req.confidence,
        "decision": req.decision,
        "agent": req.agent
    })
    return {"transaction_id": txn, "status": "logged"}
