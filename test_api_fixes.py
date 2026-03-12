"""
Test script to verify all API endpoints are working correctly
"""
import requests
import json
import io
import pandas as pd

BASE_URL = "http://localhost:8000"
API_KEY = "dev-api-key-12345"
HEADERS = {"X-API-Key": API_KEY}


def test_ingestion():
    """Test data ingestion"""
    print("\n=== Testing Data Ingestion ===")
    
    # Create sample CSV data
    sample_data = """name,age,email,salary
John Doe,30,john@example.com,50000
Jane Smith,25,jane@example.com,60000
Bob Johnson,35,bob@example.com,55000
Alice Brown,28,alice@example.com,65000
John Doe,30,john@example.com,50000"""
    
    files = {
        'file': ('test_data.csv', io.StringIO(sample_data), 'text/csv')
    }
    
    response = requests.post(
        f"{BASE_URL}/datasets/ingest",
        files=files,
        headers=HEADERS
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    if response.status_code == 200:
        job = response.json()
        return job.get('dataset_id')
    return None


def test_get_datasets():
    """Test listing datasets"""
    print("\n=== Testing List Datasets ===")
    
    response = requests.get(
        f"{BASE_URL}/datasets",
        headers=HEADERS
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    if response.status_code == 200 and response.json():
        return response.json()[0]['id']
    return None


def test_get_dataset_rows(dataset_id):
    """Test retrieving dataset rows"""
    print(f"\n=== Testing Get Dataset Rows (ID: {dataset_id}) ===")
    
    response = requests.get(
        f"{BASE_URL}/datasets/{dataset_id}/rows",
        headers=HEADERS,
        params={"limit": 5}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    return response.status_code == 200


def test_get_dataset_stats(dataset_id):
    """Test getting dataset statistics"""
    print(f"\n=== Testing Get Dataset Stats (ID: {dataset_id}) ===")
    
    response = requests.get(
        f"{BASE_URL}/datasets/{dataset_id}/stats",
        headers=HEADERS
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    return response.status_code == 200


def test_profiling(dataset_id):
    """Test dataset profiling"""
    print(f"\n=== Testing Dataset Profiling (ID: {dataset_id}) ===")
    
    response = requests.post(
        f"{BASE_URL}/datasets/{dataset_id}/profile",
        headers=HEADERS
    )
    
    print(f"Status Code: {response.status_code}")
    if response.status_code == 200:
        profile = response.json()
        print(f"Summary Stats: {json.dumps(profile.get('summary_stats_json', {}), indent=2)}")
    else:
        print(f"Error: {response.text}")
    return response.status_code == 200


def test_quality_assessment(dataset_id):
    """Test quality assessment"""
    print(f"\n=== Testing Quality Assessment (ID: {dataset_id}) ===")
    
    response = requests.post(
        f"{BASE_URL}/datasets/{dataset_id}/quality-assess",
        headers=HEADERS
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    return response.status_code == 200


def test_get_quality_issues(dataset_id):
    """Test retrieving quality issues"""
    print(f"\n=== Testing Get Quality Issues (ID: {dataset_id}) ===")
    
    response = requests.get(
        f"{BASE_URL}/datasets/{dataset_id}/issues",
        headers=HEADERS
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    return response.status_code == 200


def test_create_cleaning_rule(dataset_id):
    """Test creating a cleaning rule"""
    print(f"\n=== Testing Create Cleaning Rule (ID: {dataset_id}) ===")
    
    rule_data = {
        "name": "Remove duplicates",
        "rule_type": "drop_duplicates",
        "rule_definition_json": {
            "keys": ["name", "email"]
        },
        "description": "Remove duplicate rows based on name and email"
    }
    
    response = requests.post(
        f"{BASE_URL}/datasets/{dataset_id}/rules",
        headers=HEADERS,
        json=rule_data
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    return response.status_code == 200


def test_execute_cleaning(dataset_id):
    """Test executing cleaning rules"""
    print(f"\n=== Testing Execute Cleaning (ID: {dataset_id}) ===")
    
    response = requests.post(
        f"{BASE_URL}/datasets/{dataset_id}/clean",
        headers=HEADERS
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    return response.status_code == 200


def test_preview_cleaned(dataset_id):
    """Test previewing cleaned data"""
    print(f"\n=== Testing Preview Cleaned Data (ID: {dataset_id}) ===")
    
    response = requests.get(
        f"{BASE_URL}/datasets/{dataset_id}/cleaned-preview",
        headers=HEADERS
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    return response.status_code == 200


def main():
    """Run all tests"""
    print("=" * 80)
    print("API VALIDATION TEST SUITE")
    print("=" * 80)
    
    results = {}
    
    # Test ingestion
    dataset_id = test_ingestion()
    if not dataset_id:
        dataset_id = test_get_datasets()
    
    if not dataset_id:
        print("\n❌ FAILED: Could not get a dataset ID")
        return
    
    print(f"\n✓ Using Dataset ID: {dataset_id}")
    
    # Test all endpoints
    results['Get Datasets'] = test_get_datasets() is not None
    results['Get Dataset Rows'] = test_get_dataset_rows(dataset_id)
    results['Get Dataset Stats'] = test_get_dataset_stats(dataset_id)
    results['Profiling'] = test_profiling(dataset_id)
    results['Quality Assessment'] = test_quality_assessment(dataset_id)
    results['Get Quality Issues'] = test_get_quality_issues(dataset_id)
    results['Create Cleaning Rule'] = test_create_cleaning_rule(dataset_id)
    results['Execute Cleaning'] = test_execute_cleaning(dataset_id)
    results['Preview Cleaned Data'] = test_preview_cleaned(dataset_id)
    
    # Print summary
    print("\n" + "=" * 80)
    print("TEST RESULTS SUMMARY")
    print("=" * 80)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for test_name, result in results.items():
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {test_name}")
    
    print(f"\n{passed}/{total} tests passed")
    print("=" * 80)


if __name__ == "__main__":
    main()
