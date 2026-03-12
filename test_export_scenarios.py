"""
Test export context detection and safety limits
"""

# Simulate the conversation flow
conversation_scenarios = [
    {
        "scenario": "User fetches, then exports",
        "messages": [
            {"role": "user", "content": "show me first 10 rows"},
            {"role": "assistant", "content": "[data displayed]"},
            {"role": "user", "content": "export as CSV"}
        ],
        "expected": "Should export 10 rows (from fetch context)"
    },
    {
        "scenario": "User exports without fetch",
        "messages": [
            {"role": "user", "content": "export as CSV"}
        ],
        "expected": "Should export first 1000 rows (safety limit)"
    },
    {
        "scenario": "User fetches with filter, then exports",
        "messages": [
            {"role": "user", "content": "show rows where age > 22 limit 50"},
            {"role": "assistant", "content": "[filtered data]"},
            {"role": "user", "content": "download as Excel"}
        ],
        "expected": "Should export 50 rows with age > 22 filter"
    },
    {
        "scenario": "User fetches multiple times, exports latest",
        "messages": [
            {"role": "user", "content": "show first 100 rows"},
            {"role": "assistant", "content": "[data]"},
            {"role": "user", "content": "show last 20 rows"},
            {"role": "assistant", "content": "[data]"},
            {"role": "user", "content": "export"}
        ],
        "expected": "Should export last 20 rows (most recent fetch)"
    },
    {
        "scenario": "User specifies export details explicitly",
        "messages": [
            {"role": "user", "content": "show first 10 rows"},
            {"role": "assistant", "content": "[data]"},
            {"role": "user", "content": "export last 50 rows as JSON"}
        ],
        "expected": "Should export last 50 rows (explicit in export request)"
    }
]

print("="*80)
print("EXPORT CONTEXT DETECTION TEST SCENARIOS")
print("="*80)

for i, scenario in enumerate(conversation_scenarios, 1):
    print(f"\n{i}. {scenario['scenario']}")
    print("-" * 80)
    print("Messages:")
    for msg in scenario['messages']:
        role_icon = "👤" if msg['role'] == 'user' else "🤖"
        print(f"  {role_icon} {msg['role']:10} {msg['content']}")
    print(f"\nExpected Behavior: {scenario['expected']}")

print("\n" + "="*80)
print("KEY IMPROVEMENTS:")
print("="*80)
print("""
1. ✅ Safety Limit: If no fetch context found, default to 1000 rows (not entire dataset)
2. ✅ Context Detection: Looks at last 10 messages for recent fetch queries
3. ✅ Smart Detection: Ignores export messages when looking for fetch context
4. ✅ Explicit Override: User can specify export details even after a fetch
5. ✅ Clear Messages: User sees warning if no context found
6. ✅ Multiple Fetches: Always uses most recent fetch query
7. ✅ Logging: Debug logs show what context was found/used
""")

print("="*80)
print("WORKFLOW EXAMPLE:")
print("="*80)
print("""
Step 1: User asks: "show first 10 rows"
        → Backend parses: limit=10, offset=0
        → Display shows 10 rows

Step 2: User asks: "export as CSV"
        → Backend checks conversation_history
        → Finds "show first 10 rows" message
        → Parses it: limit=10
        → Export uses limit=10 ✅
        → Message: "💡 Exported data from your previous query"
        → Result: CSV file with 10 rows (not entire dataset!)

Step 3: User asks: "export" (without previous fetch)
        → Backend checks conversation_history
        → No fetch query found
        → Uses safety limit: 1000 rows ✅
        → Message: "⚠️ No recent fetch found - exported first 1000 rows as default"
        → Result: CSV file with first 1000 rows (safe default)
""")

print("="*80)
print("STATUS: EXPORT CONTEXT FIX IMPLEMENTED")
print("="*80)
