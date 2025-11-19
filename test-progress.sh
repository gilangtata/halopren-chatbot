#!/bin/bash

# Test Progress Tracker Script

API_KEY="rag_5My85EqFU7Ut5kMPyRbEzWWrgi416zaxuNNJFuPfq8dcpUTS"
DOC_ID=2
BASE_URL="http://localhost:8000/api/v1"

echo "=== Testing Progress Tracker ==="
echo ""

# Check current status
echo "1. Checking current document status..."
curl -s "$BASE_URL/documents/$DOC_ID/status" \
  -H "X-API-Key: $API_KEY" | python3 -m json.tool
echo ""
echo ""

# Trigger processing
echo "2. Triggering document processing..."
PROCESS_RESULT=$(curl -s "$BASE_URL/documents/$DOC_ID/process" \
  -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}')

echo "$PROCESS_RESULT" | python3 -m json.tool
echo ""

# Extract job_id
JOB_ID=$(echo "$PROCESS_RESULT" | python3 -c "import sys, json; print(json.load(sys.stdin).get('job_id', ''))" 2>/dev/null)

if [ -z "$JOB_ID" ]; then
  echo "Failed to start processing or document already processing"
  exit 1
fi

echo "Job ID: $JOB_ID"
echo ""

# Monitor progress
echo "3. Monitoring progress..."
for i in {1..10}; do
  echo "--- Check $i ($(date +%H:%M:%S)) ---"
  curl -s "$BASE_URL/documents/$DOC_ID/status" \
    -H "X-API-Key: $API_KEY" | python3 -m json.tool | grep -E '"progress_percent"|"status"|"progress_message"'
  echo ""
  sleep 3
done

echo ""
echo "=== Test Complete ==="
