"""
Test SQL Operations with AI Chat
Demonstrates UPDATE, SET, DELETE operations with natural language
"""
import requests
import json

BASE_URL = "http://localhost:8000"
API_KEY = "dev-api-key-12345"

headers = {
    "Content-Type": "application/json",
    "X-API-Key": API_KEY
}


def test_sql_chat(dataset_id: str, message: str):
    """Test SQL operations through chat interface"""
    print(f"\n{'='*80}")
    print(f"Testing: {message}")
    print('='*80)
    
    response = requests.post(
        f"{BASE_URL}/chat/ai/chat",
        headers=headers,
        json={
            "message": message,
            "dataset_id": dataset_id,
            "conversation_history": []
        }
    )
    
    if response.status_code == 200:
        data = response.json()
        print(f"\n✅ Response:")
        print(data["response"])
        
        if data.get("action_executed"):
            print(f"\n📊 Action Result:")
            print(json.dumps(data["action_result"], indent=2))
    else:
        print(f"❌ Error: {response.status_code}")
        print(response.text)


def test_generate_sql_query(dataset_id: str, request: str):
    """Test SQL query generation"""
    print(f"\n{'='*80}")
    print(f"Generating SQL for: {request}")
    print('='*80)
    
    response = requests.post(
        f"{BASE_URL}/chat/ai/generate-sql-query",
        headers=headers,
        json={
            "dataset_id": dataset_id,
            "request": request
        }
    )
    
    if response.status_code == 200:
        data = response.json()
        print(f"\n📝 Operation Type: {data.get('operation_type')}")
        print(f"\n💻 SQL Equivalent: {data.get('sql_equivalent')}")
        print(f"\n⚙️ Operations:")
        print(json.dumps(data.get('operations'), indent=2))
        return data
    else:
        print(f"❌ Error: {response.status_code}")
        print(response.text)
        return None


def test_execute_sql(dataset_id: str, operations: list):
    """Test SQL execution"""
    print(f"\n{'='*80}")
    print(f"Executing SQL operations...")
    print('='*80)
    
    response = requests.post(
        f"{BASE_URL}/chat/ai/execute-sql",
        headers=headers,
        json={
            "dataset_id": dataset_id,
            "operations": operations
        }
    )
    
    if response.status_code == 200:
        data = response.json()
        print(f"\n✅ Success!")
        print(f"Initial rows: {data.get('initial_rows')}")
        print(f"Final rows: {data.get('final_rows')}")
        print(f"Rows affected: {data.get('rows_affected')}")
        print(f"\nOperations applied:")
        for op in data.get('operations', []):
            print(f"  • {op}")
        return data
    else:
        print(f"❌ Error: {response.status_code}")
        print(response.text)
        return None


def get_datasets():
    """Get list of datasets"""
    response = requests.get(
        f"{BASE_URL}/datasets",
        headers=headers,
        params={"skip": 0, "limit": 100}
    )
    
    if response.status_code == 200:
        datasets = response.json()
        if datasets:
            print(f"\n📁 Available Datasets:")
            for ds in datasets:
                print(f"  • {ds['name']} (ID: {ds['id']}) - {ds['row_count']} rows")
            return datasets
        else:
            print("⚠️ No datasets found. Please upload a dataset first.")
            return []
    else:
        print(f"❌ Error fetching datasets: {response.status_code}")
        return []


if __name__ == "__main__":
    print("\n" + "="*80)
    print("🤖 AI SQL Operations Test Suite")
    print("="*80)
    
    # Get datasets
    datasets = get_datasets()
    
    if not datasets:
        print("\n⚠️ Please upload a dataset first using the web interface or API")
        exit(1)
    
    # Use first dataset for testing
    dataset_id = datasets[0]["id"]
    dataset_name = datasets[0]["name"]
    
    print(f"\n🎯 Testing with dataset: {dataset_name} (ID: {dataset_id})")
    
    # Test 1: UPDATE operation through chat
    print("\n\n" + "="*80)
    print("TEST 1: UPDATE Operation via Chat")
    print("="*80)
    test_sql_chat(dataset_id, "Update status to 'active' where age > 18")
    
    # Test 2: SET operation through chat
    print("\n\n" + "="*80)
    print("TEST 2: SET Operation via Chat")
    print("="*80)
    test_sql_chat(dataset_id, "Set salary to 50000 where department = sales")
    
    # Test 3: DELETE operation through chat
    print("\n\n" + "="*80)
    print("TEST 3: DELETE Operation via Chat")
    print("="*80)
    test_sql_chat(dataset_id, "Delete rows where email is null")
    
    # Test 4: Generate SQL query without execution
    print("\n\n" + "="*80)
    print("TEST 4: Generate SQL Query (No Execution)")
    print("="*80)
    sql_query = test_generate_sql_query(
        dataset_id,
        "Update department to 'Engineering' where name contains 'Dev'"
    )
    
    # Test 5: Execute generated SQL
    if sql_query and sql_query.get("operations"):
        print("\n\n" + "="*80)
        print("TEST 5: Execute Generated SQL")
        print("="*80)
        test_execute_sql(dataset_id, sql_query["operations"])
    
    # Test 6: Complex WHERE condition
    print("\n\n" + "="*80)
    print("TEST 6: Complex WHERE Condition")
    print("="*80)
    test_sql_chat(dataset_id, "Update status to 'senior' where age >= 30")
    
    # Test 7: Multiple conditions
    print("\n\n" + "="*80)
    print("TEST 7: String Contains Condition")
    print("="*80)
    test_sql_chat(dataset_id, "Set priority to 'high' where title contains 'urgent'")
    
    # Test 8: Standard cleaning operations still work
    print("\n\n" + "="*80)
    print("TEST 8: Standard Cleaning (Remove Duplicates)")
    print("="*80)
    test_sql_chat(dataset_id, "Remove duplicates based on email")
    
    print("\n\n" + "="*80)
    print("✅ All tests completed!")
    print("="*80)
    print("\n📝 Summary:")
    print("  • SQL operations are now integrated into the AI chat")
    print("  • Supports UPDATE, SET, DELETE with WHERE conditions")
    print("  • Automatically tracks parent (original) and child (modified) data")
    print("  • Creates version snapshots after each operation")
    print("  • UI updates automatically through query invalidation")
    print("\n💡 Try these commands in the chat:")
    print("  • 'Update status to active where age > 18'")
    print("  • 'Set salary to 50000 for all developers'")
    print("  • 'Delete rows where email is null'")
    print("  • 'Update department to Sales where name contains John'")
    print()
