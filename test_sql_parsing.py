"""
Test SQL parsing improvements - verify that flexible syntax is correctly parsed
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.ai_service import AIService
import logging

logging.basicConfig(level=logging.INFO)

def test_sql_parsing():
    """Test that flexible SQL syntax is properly parsed"""
    
    print("=" * 80)
    print("SQL PARSING TEST")
    print("=" * 80)
    
    # Create AI service instance (with no DB session for now)
    class MockDB:
        def query(self, *args):
            return self
        def filter(self, *args):
            return self
        def first(self):
            return None
    
    ai_service = AIService(MockDB())
    
    # Test data
    available_columns = ["employee_id", "name", "department", "salary", "bonus", "years_exp", "internships_count", "specialization"]
    column_types = {
        "employee_id": "integer",
        "name": "string",
        "department": "string",
        "salary": "integer",
        "bonus": "integer",
        "years_exp": "integer",
        "internships_count": "integer",
        "specialization": "string"
    }
    
    test_cases = [
        # Basic updates
        ("update bonus to 5000", "UPDATE", "bonus", 5000),
        ("set salary to 80000", "UPDATE", "salary", 80000),
        
        # Flexible formats - the ones that were failing before
        ("update or replace internships_count column value with 0", "UPDATE", "internships_count", 0),
        ("replace salary column value with 90000", "UPDATE", "salary", 90000),
        ("replace bonus with 10000", "UPDATE", "bonus", 10000),
        ("fill internships_count with 0", "UPDATE", "internships_count", 0),
        ("change salary to 95000", "UPDATE", "salary", 95000),
        ("set all bonus values to 8000", "UPDATE", "bonus", 8000),
        
        # NEW: "in the [column]" formats
        ("in the specialization column replace the null values with Unemployed", "UPDATE", "specialization", "Unemployed"),
        ("in salary column replace with 60000", "UPDATE", "salary", 60000),
        ("replace null values in bonus with 0", "UPDATE", "bonus", 0),
        ("fill missing values in salary with 50000", "UPDATE", "salary", 50000),
        ("replace the empty values in department with Unknown", "UPDATE", "department", "Unknown"),
        
        # With WHERE clauses
        ("update salary to 100000 where years_exp > 5", "UPDATE", "salary", 100000),
        ("set bonus to 15000 where department = Engineering", "UPDATE", "bonus", 15000),
        
        # With row limits
        ("update bonus to 3000 for first 10 rows", "UPDATE", "bonus", 3000),
        ("set salary to 70000 in top 5", "UPDATE", "salary", 70000),
    ]
    
    print("\nTesting SQL Parsing:")
    print("-" * 80)
    
    passed = 0
    failed = 0
    
    for user_request, expected_type, expected_column, expected_value in test_cases:
        print(f"\n📋 Testing: '{user_request}'")
        
        try:
            result = ai_service._parse_sql_request(user_request, available_columns, column_types)
            
            operation_type = result.get("operation_type")
            operations = result.get("operations", [])
            
            if operation_type == "NONE":
                print(f"   ❌ FAILED: Parsing returned NONE")
                print(f"      Error: {result.get('error', 'No error message')}")
                failed += 1
                continue
            
            if operation_type != expected_type:
                print(f"   ❌ FAILED: Expected type '{expected_type}', got '{operation_type}'")
                failed += 1
                continue
            
            if not operations:
                print(f"   ❌ FAILED: No operations generated")
                failed += 1
                continue
            
            first_op = operations[0]
            actual_column = first_op.get("column")
            actual_value = first_op.get("value")
            
            if actual_column != expected_column:
                print(f"   ❌ FAILED: Expected column '{expected_column}', got '{actual_column}'")
                failed += 1
                continue
            
            if actual_value != expected_value:
                print(f"   ❌ FAILED: Expected value '{expected_value}', got '{actual_value}'")
                failed += 1
                continue
            
            print(f"   ✅ PASSED")
            print(f"       Operation: {first_op.get('action')} {actual_column} = {actual_value}")
            if first_op.get("condition"):
                cond = first_op['condition']
                print(f"       Condition: {cond['column']} {cond.get('operator')} {cond.get('value', '')}")
            if first_op.get("row_limit"):
                print(f"       Row Limit: {first_op['row_limit']}")
            passed += 1
            
        except Exception as e:
            print(f"   ❌ ERROR: {e}")
            import traceback
            traceback.print_exc()
            failed += 1
    
    print("\n" + "=" * 80)
    print(f"RESULTS: {passed} passed, {failed} failed out of {len(test_cases)} tests")
    print("=" * 80)
    
    if failed == 0:
        print("\n🎉 ALL TESTS PASSED! Flexible SQL parsing is working correctly.")
        print("\n✅ These user requests will now EXECUTE operations instead of just acknowledging:")
        print("   • 'update or replace [column] with [value]'")
        print("   • 'replace [column] column value with [value]'")
        print("   • 'fill [column] with [value]'")
        print("   • 'change [column] to [value]'")
        print("   • 'set all [column] values to [value]'")
        print("   • 'in [the] [column] replace [null values] with [value]'  ← NEW!")
        print("   • 'replace null values in [column] with [value]'  ← NEW!")
        print("   • 'fill missing values in [column] with [value]'  ← NEW!")
        return True
    else:
        print(f"\n❌ {failed} tests failed")
        return False


if __name__ == "__main__":
    try:
        success = test_sql_parsing()
        exit(0 if success else 1)
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        exit(1)
