"""
Test export functionality with complex filters for all formats
"""
import requests
import json

BASE_URL = "http://localhost:8000"
API_KEY = "dev-api-key-12345"

def test_export_with_filters():
    """Test various export scenarios with filters"""
    
    print("="*80)
    print("TESTING EXPORT FUNCTIONALITY WITH FILTERS")
    print("="*80)
    
    # Assume we have a dataset with ID - replace with actual dataset ID
    # You can get this by listing datasets first
    
    # Test 1: Export with simple filter to CSV
    print("\n1. Export with simple filter to CSV")
    print("-" * 80)
    response = requests.post(
        f"{BASE_URL}/chat/ai/chat",
        headers={"Content-Type": "application/json", "X-API-Key": API_KEY},
        json={
            "message": "export rows where age > 25 as CSV",
            "dataset_id": "YOUR_DATASET_ID_HERE",  # Replace this
            "conversation_history": []
        }
    )
    if response.ok:
        result = response.json()
        print(f"Response: {result['response'][:200]}...")
        if result.get('action_result'):
            print(f"Download URL: {result['action_result'].get('download_url')}")
            print(f"Rows exported: {result['action_result'].get('rows_exported')}")
    else:
        print(f"Error: {response.status_code} - {response.text}")
    
    # Test 2: Export with multiple filters to Excel
    print("\n2. Export with multiple filters to Excel")
    print("-" * 80)
    response = requests.post(
        f"{BASE_URL}/chat/ai/chat",
        headers={"Content-Type": "application/json", "X-API-Key": API_KEY},
        json={
            "message": "export where age > 25 and department = Engineering as Excel",
            "dataset_id": "YOUR_DATASET_ID_HERE",
            "conversation_history": []
        }
    )
    if response.ok:
        result = response.json()
        print(f"Response: {result['response'][:200]}...")
        if result.get('action_result'):
            print(f"Download URL: {result['action_result'].get('download_url')}")
    else:
        print(f"Error: {response.status_code}")
    
    # Test 3: Export specific columns with filter to JSON
    print("\n3. Export specific columns with filter to JSON")
    print("-" * 80)
    response = requests.post(
        f"{BASE_URL}/chat/ai/chat",
        headers={"Content-Type": "application/json", "X-API-Key": API_KEY},
        json={
            "message": "export name, email, age where age >= 30 as JSON",
            "dataset_id": "YOUR_DATASET_ID_HERE",
            "conversation_history": []
        }
    )
    if response.ok:
        result = response.json()
        print(f"Response: {result['response'][:200]}...")
        if result.get('action_result'):
            print(f"Download URL: {result['action_result'].get('download_url')}")
            print(f"Columns: {result['action_result'].get('columns')}")
    else:
        print(f"Error: {response.status_code}")
    
    # Test 4: Export with sorting to Parquet
    print("\n4. Export with sorting to Parquet")
    print("-" * 80)
    response = requests.post(
        f"{BASE_URL}/chat/ai/chat",
        headers={"Content-Type": "application/json", "X-API-Key": API_KEY},
        json={
            "message": "export where salary > 50000 order by salary desc as parquet",
            "dataset_id": "YOUR_DATASET_ID_HERE",
            "conversation_history": []
        }
    )
    if response.ok:
        result = response.json()
        print(f"Response: {result['response'][:200]}...")
        if result.get('action_result'):
            print(f"Download URL: {result['action_result'].get('download_url')}")
    else:
        print(f"Error: {response.status_code}")
    
    # Test 5: Export first N rows with filter
    print("\n5. Export first N rows with filter")
    print("-" * 80)
    response = requests.post(
        f"{BASE_URL}/chat/ai/chat",
        headers={"Content-Type": "application/json", "X-API-Key": API_KEY},
        json={
            "message": "export first 10 rows where active = true as CSV",
            "dataset_id": "YOUR_DATASET_ID_HERE",
            "conversation_history": []
        }
    )
    if response.ok:
        result = response.json()
        print(f"Response: {result['response'][:200]}...")
        if result.get('action_result'):
            print(f"Download URL: {result['action_result'].get('download_url')}")
            print(f"Rows: {result['action_result'].get('rows_exported')}")
    else:
        print(f"Error: {response.status_code}")
    
    # Test 6: Export to SQL format
    print("\n6. Export with filter to SQL")
    print("-" * 80)
    response = requests.post(
        f"{BASE_URL}/chat/ai/chat",
        headers={"Content-Type": "application/json", "X-API-Key": API_KEY},
        json={
            "message": "export where status = 'active' as SQL",
            "dataset_id": "YOUR_DATASET_ID_HERE",
            "conversation_history": []
        }
    )
    if response.ok:
        result = response.json()
        print(f"Response: {result['response'][:200]}...")
        if result.get('action_result'):
            print(f"Download URL: {result['action_result'].get('download_url')}")
    else:
        print(f"Error: {response.status_code}")
    
    print("\n" + "="*80)
    print("TESTING COMPLETE")
    print("="*80)
    print("\nInstructions:")
    print("1. Replace 'YOUR_DATASET_ID_HERE' with an actual dataset ID")
    print("2. Make sure backend is running (uvicorn app.main:app --reload)")
    print("3. Run: python test_export_filters.py")
    print("\nExpected results:")
    print("• All formats (CSV, Excel, JSON, Parquet, SQL) should generate")
    print("• Filters should be properly applied")
    print("• Download URLs should be returned in response")
    print("• Files should be saved in temp_exports/ directory")

if __name__ == "__main__":
    test_export_with_filters()
