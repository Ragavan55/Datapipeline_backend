"""Test Groq API directly"""
import os
from app.config import settings
import requests
import json

print("="*70)
print("Direct Groq API Test")
print("="*70)

# Get API key from settings
api_key = settings.groq_api_key or os.getenv("GROQ_API_KEY", "")
api_key = api_key.strip().strip('"').strip("'") if api_key else ""

print(f"\nAPI Key Found: {bool(api_key)}")
if api_key:
    print(f"API Key Length: {len(api_key)}")
    print(f"First 10 chars: {api_key[:10]}...")
    print(f"Last 4 chars: ...{api_key[-4:]}")
else:
    print("❌ NO API KEY!")
    exit(1)

# Test API directly
url = "https://api.groq.com/openai/v1/chat/completions"
headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json"
}

payload = {
    "model": "llama3-70b-8192",
    "messages": [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Say exactly: GROQ API WORKS"}
    ],
    "temperature": 0.7,
    "max_tokens": 100
}

print("\nCalling Groq API...")
try:
    response = requests.post(url, headers=headers, json=payload, timeout=30)
    print(f"Status Code: {response.status_code}")
    
    if response.status_code == 200:
        result = response.json()
        print("\n✅ SUCCESS!")
        print(f"Response: {result['choices'][0]['message']['content']}")
    else:
        print(f"\n❌ ERROR!")
        print(f"Response: {response.text}")
except Exception as e:
    print(f"\n❌ EXCEPTION: {e}")
    print(f"Type: {type(e).__name__}")

print("\n"+"="*70)
