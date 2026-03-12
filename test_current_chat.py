"""Test what the AI chat endpoint is ACTUALLY returning"""
import requests
import json

url = "http://localhost:8000/chat/ai/chat"
headers = {
    "Content-Type": "application/json",
    "X-API-Key": "dev-api-key-12345"
}

# Test with simple "hi"
data = {
    "message": "hi",
    "dataset_id": None,
    "conversation_history": []
}

print("="*70)
print("Testing: 'hi'")
print("="*70)

response = requests.post(url, headers=headers, json=data)
result = response.json()

print(f"\nModel: {result.get('model')}")
print(f"Action Executed: {result.get('action_executed')}")
print(f"\nResponse:")
print("-"*70)
print(result.get('response'))
print("-"*70)

# Test with a data cleaning request
print("\n" + "="*70)
print("Testing: 'Remove duplicates from my data'")
print("="*70)

data2 = {
    "message": "Remove duplicates from my data",
    "dataset_id": None,
    "conversation_history": []
}

response2 = requests.post(url, headers=headers, json=data2)
result2 = response2.json()

print(f"\nModel: {result2.get('model')}")
print(f"Action Executed: {result2.get('action_executed')}")
print(f"\nResponse:")
print("-"*70)
print(result2.get('response'))
print("-"*70)
