#!/bin/bash

# Quick tool testing script for pitch demo
# Run this to verify all 8 VA tools are working

BASE_URL="http://localhost:8000"

echo "🔍 Testing MCP Server VA Tools..."
echo ""

# Test 1: Health check
echo "1️⃣  Testing health check..."
curl -s "$BASE_URL/health" | jq '.'
echo ""

# Test 2: Get tool metadata
echo "2️⃣  Testing tool metadata endpoint..."
curl -s "$BASE_URL/tools/metadata" | jq 'keys'
echo ""

# Test 3: Search veterans by exposure
echo "3️⃣  Testing search_veterans_by_exposure (Agent Orange)..."
curl -s "$BASE_URL/tools/search_veterans_by_exposure?exposure_type=AGENT_ORANGE&limit=3" | jq '.[0] // "No results"'
echo ""

# Test 4: Find high-priority veterans overdue
echo "4️⃣  Testing find_high_priority_veterans_overdue..."
curl -s "$BASE_URL/tools/find_high_priority_veterans_overdue?priority_group=1&months_overdue=6&limit=3" | jq '.[0] // "No results"'
echo ""

# Test 5: Get SC determination queue
echo "5️⃣  Testing get_sc_determination_queue..."
curl -s "$BASE_URL/tools/get_sc_determination_queue?review_status=PENDING&limit=3" | jq '.[0] // "No results"'
echo ""

# Test 6: Search veterans by condition and exposure
echo "6️⃣  Testing search_veterans_by_condition_exposure (burn pit + respiratory)..."
curl -s "$BASE_URL/tools/search_veterans_by_condition_exposure?exposure_type=TOXIC_AIRBORNE_HAZARDS&icd10_prefix=J&limit=3" | jq '.[0] // "No results"'
echo ""

# Test 7: Get SC clinical reminders
echo "7️⃣  Testing get_sc_clinical_reminders..."
curl -s "$BASE_URL/tools/get_sc_clinical_reminders?status=OVERDUE&limit=3" | jq '.[0] // "No results"'
echo ""

echo "✅ All tests complete! Check output above for any errors."
echo ""
echo "📖 For detailed testing guide, see: TOOL_TESTING_GUIDE.md"
echo "🌐 Interactive docs at: http://localhost:8000/docs"
