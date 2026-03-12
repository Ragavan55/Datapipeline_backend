"""Direct test of AI service to see if API key is working"""
import requests
import json

# Test the chat endpoint
url = "http://localhost:8000/chat/ai/chat"
headers = {
    "Content-Type": "application/json",
    "X-API-Key": "dev-api-key-12345"
}

# Test 1: Simple question
data = {
    "message": "Say EXACTLY these words: AI IS ALIVE",
    "dataset_id": None,
    "conversation_history": []
}

print("="*70)
print("Testing AI Chat Endpoint")
print("="*70)

response = requests.post(url, headers=headers, json=data)
result = response.json()

print(f"\n Model Used: {result['model']}")
print(f"\nFull Response:")
print("-"*70)
print(result['response'])
print("-"*70)

# Check if response is generic fallback or actual AI
if "AI IS ALIVE" in result['response']:
    print("\n✅ SUCCESS! AI API is working!")
elif "I can help" in result['response'] or "Remove duplicates" in result['response']:
    print("\n❌ FAIL! Still using fallback pattern matching")
    print("\nThis means:")
    print("  1. API key not loaded, OR")
    print("  2. API call is failing silently")
else:
    print("\n🤔 Got a different response - check if it's AI-generated")

print("\n"+"="*70)
