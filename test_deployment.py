#!/usr/bin/env python3
"""
RichBooks Deployment Test Script
Tests all components of the RichBooks system
"""

import sys
import time
import json
import requests
from typing import Dict, List, Tuple

# Configuration
BASE_URLS = {
    "bookkeeper": "http://localhost:8002",
    "cfo": "http://localhost:8001",
    "mcp": "http://localhost:8000",
    "frontend": "http://localhost:8080"
}

# Colors for output
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
RESET = '\033[0m'


def print_header(text: str):
    """Print a formatted header"""
    print(f"\n{BLUE}{'=' * 70}{RESET}")
    print(f"{BLUE}{text:^70}{RESET}")
    print(f"{BLUE}{'=' * 70}{RESET}\n")


def print_test(name: str, passed: bool, message: str = ""):
    """Print test result"""
    status = f"{GREEN}✓ PASS{RESET}" if passed else f"{RED}✗ FAIL{RESET}"
    print(f"{status} | {name}")
    if message:
        print(f"       {message}")


def test_health_check(service: str, url: str) -> Tuple[bool, str]:
    """Test health endpoint for a service"""
    try:
        response = requests.get(f"{url}/health", timeout=10)
        if response.status_code == 200:
            data = response.json() if response.headers.get('content-type') == 'application/json' else {}
            return True, f"Status: {response.status_code}, Response: {data}"
        else:
            return False, f"Status: {response.status_code}"
    except Exception as e:
        return False, str(e)


def test_database_data() -> Tuple[bool, str]:
    """Test if database has been populated with data"""
    try:
        response = requests.post(
            f"{BASE_URLS['bookkeeper']}/query",
            json={"prompt": "How many total transactions are in the database?"},
            timeout=30
        )
        
        if response.status_code == 200:
            data = response.json()
            answer = data.get('answer', '')
            
            # Check if the answer mentions a number
            import re
            numbers = re.findall(r'\d+', answer)
            
            if numbers and int(numbers[0]) > 0:
                return True, f"Found {numbers[0]} transactions"
            else:
                return False, "No transactions found in database"
        else:
            return False, f"HTTP {response.status_code}"
    except Exception as e:
        return False, str(e)


def test_cfo_query() -> Tuple[bool, str]:
    """Test CFO agent with a financial query"""
    try:
        response = requests.post(
            f"{BASE_URLS['cfo']}/query",
            json={"prompt": "What is the total revenue across all restaurants?"},
            timeout=60
        )
        
        if response.status_code == 200:
            data = response.json()
            answer = data.get('answer', '')
            sql_queries = data.get('sql_queries', [])
            
            if answer and len(answer) > 10:
                return True, f"Query executed. SQL queries: {len(sql_queries)}"
            else:
                return False, "Empty or invalid response"
        else:
            return False, f"HTTP {response.status_code}"
    except Exception as e:
        return False, str(e)


def test_bookkeeper_query() -> Tuple[bool, str]:
    """Test Bookkeeper agent with a view query"""
    try:
        response = requests.post(
            f"{BASE_URLS['bookkeeper']}/query",
            json={"prompt": "Show me the last 5 transactions"},
            timeout=60
        )
        
        if response.status_code == 200:
            data = response.json()
            answer = data.get('answer', '')
            operations = data.get('operations', [])
            
            if answer and len(answer) > 10:
                return True, f"Query executed. Operations: {len(operations)}"
            else:
                return False, "Empty or invalid response"
        else:
            return False, f"HTTP {response.status_code}"
    except Exception as e:
        return False, str(e)


def test_bookkeeper_insert() -> Tuple[bool, str]:
    """Test Bookkeeper agent with an insert operation"""
    try:
        response = requests.post(
            f"{BASE_URLS['bookkeeper']}/query",
            json={"prompt": "Add a test transaction for restaurant 1: $99.99 for testing purposes on 2024-07-10"},
            timeout=60
        )
        
        if response.status_code == 200:
            data = response.json()
            answer = data.get('answer', '')
            operations = data.get('operations', [])
            
            # Check if an insert operation was performed
            has_insert = any(op.get('function') == 'insert_transaction' for op in operations)
            
            if has_insert:
                return True, f"Transaction inserted successfully"
            else:
                return False, "No insert operation detected"
        else:
            return False, f"HTTP {response.status_code}"
    except Exception as e:
        return False, str(e)


def test_frontend() -> Tuple[bool, str]:
    """Test frontend is accessible"""
    try:
        response = requests.get(BASE_URLS['frontend'], timeout=10)
        if response.status_code == 200 and 'RichBooks' in response.text:
            return True, "Frontend loaded successfully"
        else:
            return False, f"Status: {response.status_code}"
    except Exception as e:
        return False, str(e)


def main():
    """Run all tests"""
    print_header("RichBooks Deployment Test Suite")
    
    print(f"{YELLOW}Testing RichBooks components...{RESET}\n")
    print(f"Base URLs:")
    for service, url in BASE_URLS.items():
        print(f"  - {service:15} {url}")
    
    # Track results
    results = []
    
    # Test 1: Health Checks
    print_header("1. Health Check Tests")
    
    for service, url in BASE_URLS.items():
        if service == "frontend":
            # Frontend doesn't have /health endpoint with JSON, skip for now
            continue
        passed, message = test_health_check(service, url)
        print_test(f"{service.capitalize()} Health", passed, message)
        results.append(passed)
    
    # Wait a bit for services to be fully ready
    print(f"\n{YELLOW}Waiting 5 seconds for services to be ready...{RESET}")
    time.sleep(5)
    
    # Test 2: Database Population
    print_header("2. Database Tests")
    
    passed, message = test_database_data()
    print_test("Database has data", passed, message)
    results.append(passed)
    
    # Test 3: CFO Agent
    print_header("3. CFO Agent Tests")
    
    print(f"{YELLOW}Testing CFO financial query (may take 10-30 seconds)...{RESET}")
    passed, message = test_cfo_query()
    print_test("CFO financial query", passed, message)
    results.append(passed)
    
    # Test 4: Bookkeeper Agent
    print_header("4. Bookkeeper Agent Tests")
    
    print(f"{YELLOW}Testing Bookkeeper view query (may take 10-30 seconds)...{RESET}")
    passed, message = test_bookkeeper_query()
    print_test("Bookkeeper view query", passed, message)
    results.append(passed)
    
    print(f"\n{YELLOW}Testing Bookkeeper insert (may take 10-30 seconds)...{RESET}")
    passed, message = test_bookkeeper_insert()
    print_test("Bookkeeper insert transaction", passed, message)
    results.append(passed)
    
    # Test 5: Frontend
    print_header("5. Frontend Tests")
    
    passed, message = test_frontend()
    print_test("Frontend accessible", passed, message)
    results.append(passed)
    
    # Summary
    print_header("Test Summary")
    
    total = len(results)
    passed_count = sum(results)
    failed_count = total - passed_count
    
    print(f"Total Tests: {total}")
    print(f"{GREEN}Passed: {passed_count}{RESET}")
    print(f"{RED}Failed: {failed_count}{RESET}")
    print(f"Success Rate: {(passed_count/total)*100:.1f}%\n")
    
    if failed_count == 0:
        print(f"{GREEN}🎉 All tests passed! RichBooks is ready.{RESET}")
        print(f"\n{BLUE}Access the application:{RESET}")
        print(f"  Frontend:   {BASE_URLS['frontend']}")
        print(f"  CFO Agent:  {BASE_URLS['cfo']}")
        print(f"  Bookkeeper: {BASE_URLS['bookkeeper']}")
        print(f"  MCP:        {BASE_URLS['mcp']}")
        return 0
    else:
        print(f"{RED}❌ Some tests failed. Check the logs above for details.{RESET}")
        return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print(f"\n{YELLOW}Tests interrupted by user{RESET}")
        sys.exit(1)
    except Exception as e:
        print(f"\n{RED}Unexpected error: {e}{RESET}")
        sys.exit(1)

