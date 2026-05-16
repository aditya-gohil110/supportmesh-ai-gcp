import os
from google import genai

client = genai.Client(
    vertexai=True,
    project=os.environ.get("GOOGLE_CLOUD_PROJECT"),
    location="us-central1"
)

for model in client.models.list():
    print(model.name)
