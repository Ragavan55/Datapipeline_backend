"""
Test script for AI-powered features using advanced language models
Tests: chat, query generation, export, and report generation
"""
import requests
import json

BASE_URL = "http://localhost:8000"
API_KEY = "dev-api-key-12345"

headers = {
    "X-API-Key": API_KEY,
    "Content-Type": "application/json"
}


def print_section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")


def test_upload_sample_data():
    """Upload sample dataset for testing"""
    print_section("1. Uploading Sample Dataset")
    
    # Upload a CSV file
    csv_data = """name,age,salary,department,email
John Doe,32,75000,Engineering,john@example.com
Jane Smith,28,68000,Marketing,jane@example.com
Bob Johnson,45,92000,Sales,bob@example.com
Alice Brown,35,82000,Engineering,alice@example.com
John Doe,32,75000,Engineering,john@example.com
Carol White,29,NULL,Product,carol@example.com
David Lee,NULL,88000,Engineering,david@example.com"""
    
    files = {"file": ("test_data.csv", csv_data, "text/csv")}
    headers_upload = {"X-API-Key": API_KEY}
    
    response = requests.post(
        f"{BASE_URL}/datasets/ingest",
        files=files,
        headers=headers_upload
    )
    
    if response.status_code == 200:
        job = response.json()
        dataset_id = job.get("dataset_id")
        print(f"✅ Upload successful!")
        print(f"   Dataset ID: {dataset_id}")
        print(f"   Job Status: {job.get('status')}")
        return dataset_id
    else:
        print(f"❌ Upload failed: {response.text}")
        return None


def test_ai_chat(dataset_id):
    """Test AI chat functionality"""
    print_section("2. Testing AI Chat (AI Service)")
    
    messages = [
        "What can you tell me about this dataset?",
        "How can I clean this data?",
        "I want to remove duplicates based on name and email"
    ]
    
    for msg in messages:
        print(f"User: {msg}")
        
        response = requests.post(
            f"{BASE_URL}/chat/ai/chat",
            headers=headers,
            json={
                "message": msg,
                "dataset_id": dataset_id
            }
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"AI: {result.get('response')}")
            print(f"   Model: {result.get('model')}\n")
        else:
            print(f"❌ Error: {response.text}\n")


def test_generate_cleaning_query(dataset_id):
    """Test AI query generation for cleaning"""
    print_section("3. Testing Cleaning Query Generation")
    
    request = "Remove duplicate rows based on name and email columns, and fill missing salary values with the average salary"
    
    print(f"Request: {request}\n")
    
    response = requests.post(
        f"{BASE_URL}/chat/ai/generate-cleaning-query",
        headers=headers,
        json={
            "dataset_id": dataset_id,
            "request": request
        }
    )
    
    if response.status_code == 200:
        plan = response.json()
        print("✅ Cleaning Plan Generated:")
        print(json.dumps(plan, indent=2))
        return plan
    else:
        print(f"❌ Error: {response.text}")
        return None


def test_generate_export_config(dataset_id):
    """Test AI export configuration generation"""
    print_section("4. Testing Export Configuration Generation")
    
    requests_to_test = [
        "Export as CSV with only name, email, and salary columns",
        "Export to Excel spreadsheet",
        "Export as JSON with department filtering to Engineering only"
    ]
    
    for req in requests_to_test:
        print(f"Request: {req}\n")
        
        response = requests.post(
            f"{BASE_URL}/chat/ai/generate-export",
            headers=headers,
            json={
                "dataset_id": dataset_id,
                "request": req
            }
        )
        
        if response.status_code == 200:
            config = response.json()
            print("✅ Export Config:")
            print(json.dumps(config, indent=2))
            print()
        else:
            print(f"❌ Error: {response.text}\n")


def test_export_with_ai(dataset_id):
    """Test actual export using AI-generated config"""
    print_section("5. Testing AI-Powered Export")
    
    # Test CSV export with filters
    ai_config = {
        "format": "csv",
        "columns": ["name", "email", "department"],
        "filters": {},
        "options": {"delimiter": ","}
    }
    
    print(f"Export Config: {json.dumps(ai_config, indent=2)}\n")
    
    response = requests.post(
        f"{BASE_URL}/datasets/{dataset_id}/export-ai",
        headers=headers,
        json=ai_config
    )
    
    if response.status_code == 200:
        # Save to file
        with open("export_test.csv", "wb") as f:
            f.write(response.content)
        print("✅ Export successful! Saved to: export_test.csv")
        print(f"   Content preview:\n{response.content.decode()[:200]}...")
    else:
        print(f"❌ Export failed: {response.text}")


def test_generate_report(dataset_id):
    """Test AI report generation"""
    print_section("6. Testing Report Generation")
    
    request = "Generate a comprehensive data quality summary report"
    
    print(f"Request: {request}\n")
    
    response = requests.post(
        f"{BASE_URL}/chat/ai/generate-report",
        headers=headers,
        json={
            "dataset_id": dataset_id,
            "request": request
        }
    )
    
    if response.status_code == 200:
        report = response.json()
        print("✅ Report Generated:")
        print(json.dumps(report, indent=2))
    else:
        print(f"❌ Error: {response.text}")


def test_ai_suggestions(dataset_id):
    """Test AI suggestions for data manipulations"""
    print_section("7. Testing AI Suggestions")
    
    response = requests.get(
        f"{BASE_URL}/chat/ai/suggest-manipulations/{dataset_id}",
        headers=headers
    )
    
    if response.status_code == 200:
        suggestions = response.json()
        print("✅ AI Suggestions:")
        print(json.dumps(suggestions, indent=2))
    else:
        print(f"❌ Error: {response.text}")


def main():
    print("""
    ╔═══════════════════════════════════════════════════════════╗
    ║   AI-Powered Data Quality Pipeline Test Suite            ║
    ║   Using Advanced AI via Groq                              ║
    ╚═══════════════════════════════════════════════════════════╝
    """)
    
    # Run tests
    dataset_id = test_upload_sample_data()
    
    if not dataset_id:
        print("\n❌ Cannot continue without dataset. Check if backend is running.")
        return
    
    # Test AI features
    test_ai_chat(dataset_id)
    test_generate_cleaning_query(dataset_id)
    test_generate_export_config(dataset_id)
    test_export_with_ai(dataset_id)
    test_generate_report(dataset_id)
    test_ai_suggestions(dataset_id)
    
    print("\n" + "="*60)
    print("  ✅ All AI integration tests completed!")
    print("="*60)
    print(f"\n💡 Dataset ID for manual testing: {dataset_id}")
    print(f"📝 API Documentation: {BASE_URL}/docs")
    print("\n⚠️  Note: If you see fallback responses, set GROQ_API_KEY in .env file")
    print("   Get free API key at: https://console.groq.com/keys\n")


if __name__ == "__main__":
    main()
