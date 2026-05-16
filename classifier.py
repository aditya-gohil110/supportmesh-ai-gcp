import json
import os
from google import genai
from dotenv import load_dotenv

load_dotenv()

client = genai.Client(
    vertexai=True,
    project=os.getenv("GOOGLE_CLOUD_PROJECT"),
    location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-east4")
)

MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

def classify_message(message: str) -> dict:
    prompt = (
        "You are an airline customer support AI classifier.\n\n"
        "Analyze this customer message and return ONLY a JSON object with these fields:\n"
        "- intent: one of [flight_delay, cancellation, refund_request, baggage_issue, booking_change, general_complaint, compliment, other]\n"
        "- sentiment: one of [frustrated, angry, neutral, satisfied, urgent]\n"
        "- priority: one of [HIGH, MEDIUM, LOW]\n"
        "- confidence: a float between 0 and 1\n"
        "- reasoning: one sentence explaining your classification\n\n"
        f'Customer message: "{message}"\n\n'
        "Return only valid JSON, no explanation, no markdown."
    )
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt
    )
    text = response.text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    return json.loads(text.strip())

if __name__ == "__main__":
    test_messages = [
        "my flight was cancelled and I want a full refund immediately",
        "my bag never arrived and nobody is helping me",
        "just wanted to say the crew was amazing thank you",
    ]
    for msg in test_messages:
        result = classify_message(msg)
        print(f"\nMessage: {msg}")
        print(json.dumps(result, indent=2))
