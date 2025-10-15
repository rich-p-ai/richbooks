"""
Bookkeeper Agent - Data Entry and Transaction Management Agent
Uses OpenAI Assistants API with function calling for SQL INSERT/SELECT operations
"""

import os
import json
import time
from typing import Optional
from datetime import datetime
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import psycopg2
from openai import OpenAI

# Initialize FastAPI app
app = FastAPI(title="RichBooks Bookkeeper Agent", version="1.0.0")

# Initialize OpenAI client
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# Database configuration
DB_CONFIG = {
    "host": os.getenv("POSTGRES_HOST", "postgres-service.richbooks.svc.cluster.local"),
    "port": os.getenv("POSTGRES_PORT", "5432"),
    "database": os.getenv("POSTGRES_DB", "richbooks"),
    "user": os.getenv("POSTGRES_USER", "richbooks"),
    "password": os.getenv("POSTGRES_PASSWORD", "richbooks123")
}

# Store assistant ID (created on first use)
ASSISTANT_ID = None


class QueryRequest(BaseModel):
    """Request model for bookkeeper queries"""
    prompt: str


class QueryResponse(BaseModel):
    """Response model for bookkeeper responses"""
    answer: str
    operations: Optional[list] = []


def get_db_connection():
    """Create database connection"""
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        return conn
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database connection error: {str(e)}")


def execute_select_query(sql: str) -> str:
    """
    Execute SELECT query and return results as JSON string
    """
    
    # Safety check - only allow SELECT queries
    sql_upper = sql.upper().strip()
    if not sql_upper.startswith("SELECT"):
        return json.dumps({"error": "Only SELECT queries are allowed in this function"})
    
    conn = get_db_connection()
    
    try:
        cursor = conn.cursor()
        cursor.execute(sql)
        
        # Fetch results
        results = cursor.fetchall()
        
        # Get column names
        column_names = [desc[0] for desc in cursor.description] if cursor.description else []
        
        # Convert to list of dictionaries
        result_list = [
            dict(zip(column_names, row))
            for row in results
        ]
        
        cursor.close()
        conn.close()
        
        return json.dumps({"results": result_list, "row_count": len(result_list)})
        
    except Exception as e:
        if conn:
            conn.close()
        return json.dumps({"error": str(e)})


def insert_transaction(restaurant_id: int, amount: float, description: str, date: str) -> str:
    """
    Insert a new transaction into the ledger
    Returns success message with inserted ID
    """
    
    conn = get_db_connection()
    
    try:
        cursor = conn.cursor()
        
        # Insert the transaction
        insert_sql = """
            INSERT INTO ledger (restaurant_id, amount, description, date)
            VALUES (%s, %s, %s, %s)
            RETURNING id
        """
        
        cursor.execute(insert_sql, (restaurant_id, amount, description, date))
        inserted_id = cursor.fetchone()[0]
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return json.dumps({
            "success": True,
            "message": f"Transaction inserted successfully",
            "id": inserted_id,
            "restaurant_id": restaurant_id,
            "amount": amount,
            "description": description,
            "date": date
        })
        
    except Exception as e:
        if conn:
            conn.rollback()
            conn.close()
        return json.dumps({"success": False, "error": str(e)})


def get_or_create_assistant():
    """Get or create the Bookkeeper Assistant"""
    global ASSISTANT_ID
    
    if ASSISTANT_ID:
        return ASSISTANT_ID
    
    # Define the functions for the assistant
    tools = [
        {
            "type": "function",
            "function": {
                "name": "execute_select_query",
                "description": "Execute a SELECT query on the ledger database to retrieve transaction information. Use this to view, search, or analyze existing transactions.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sql": {
                            "type": "string",
                            "description": "The SQL SELECT query to execute. Only SELECT queries are allowed. The ledger table has columns: id, restaurant_id, amount, description, date, updated_at."
                        }
                    },
                    "required": ["sql"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "insert_transaction",
                "description": "Insert a new transaction into the ledger. Use this to record new revenue (positive amounts) or expenses (negative amounts).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "restaurant_id": {
                            "type": "integer",
                            "description": "The restaurant ID (1, 2, 3, etc.). Default to 1 if not specified."
                        },
                        "amount": {
                            "type": "number",
                            "description": "Transaction amount. Positive for revenue, negative for expenses. Do not include currency symbols."
                        },
                        "description": {
                            "type": "string",
                            "description": "Description of the transaction (e.g., 'Food sales', 'Supplies purchase')."
                        },
                        "date": {
                            "type": "string",
                            "description": "Transaction date in YYYY-MM-DD format. Use today's date if not specified."
                        }
                    },
                    "required": ["restaurant_id", "amount", "description", "date"]
                }
            }
        }
    ]
    
    # Create the assistant
    assistant = client.beta.assistants.create(
        name="RichBooks Bookkeeper",
        instructions="""You are a professional bookkeeper for restaurant businesses.
        You help with data entry, transaction recording, and viewing ledger information.
        
        The ledger table contains:
        - id: unique transaction ID
        - restaurant_id: restaurant identifier (1, 2, 3, etc.)
        - amount: transaction amount (positive = revenue, negative = expenses)
        - description: transaction description
        - date: transaction date (YYYY-MM-DD format)
        - updated_at: last update timestamp
        
        Your capabilities:
        1. Record new transactions (revenue and expenses)
        2. View and search existing transactions
        3. Display recent transactions
        4. Answer questions about transaction data
        
        When recording transactions:
        - Use positive amounts for revenue (sales, income)
        - Use negative amounts for expenses (purchases, bills)
        - Be clear and descriptive in transaction descriptions
        - Use today's date if not specified
        - Default to restaurant_id 1 if not specified
        
        When viewing transactions:
        - Show the most recent transactions by default
        - Format amounts with currency symbols in your response
        - Present data in a clear, organized manner
        
        Always be professional and accurate with financial data.""",
        model="gpt-4o",
        tools=tools
    )
    
    ASSISTANT_ID = assistant.id
    return ASSISTANT_ID


def run_assistant(prompt: str) -> dict:
    """
    Run the assistant with the given prompt
    Handles function calling for SQL operations
    """
    
    assistant_id = get_or_create_assistant()
    
    # Create a thread
    thread = client.beta.threads.create()
    
    # Add user message
    client.beta.threads.messages.create(
        thread_id=thread.id,
        role="user",
        content=prompt
    )
    
    # Run the assistant
    run = client.beta.threads.runs.create(
        thread_id=thread.id,
        assistant_id=assistant_id
    )
    
    operations = []
    
    # Wait for completion and handle function calls
    max_iterations = 10
    iteration = 0
    
    while iteration < max_iterations:
        iteration += 1
        
        # Check run status
        run = client.beta.threads.runs.retrieve(
            thread_id=thread.id,
            run_id=run.id
        )
        
        if run.status == "completed":
            break
        
        elif run.status == "requires_action":
            # Handle function calls
            tool_outputs = []
            
            for tool_call in run.required_action.submit_tool_outputs.tool_calls:
                function_name = tool_call.function.name
                arguments = json.loads(tool_call.function.arguments)
                
                operations.append({
                    "function": function_name,
                    "arguments": arguments
                })
                
                if function_name == "execute_select_query":
                    sql = arguments.get("sql", "")
                    result = execute_select_query(sql)
                    
                    tool_outputs.append({
                        "tool_call_id": tool_call.id,
                        "output": result
                    })
                
                elif function_name == "insert_transaction":
                    restaurant_id = arguments.get("restaurant_id", 1)
                    amount = arguments.get("amount", 0)
                    description = arguments.get("description", "")
                    date = arguments.get("date", datetime.now().strftime("%Y-%m-%d"))
                    
                    result = insert_transaction(restaurant_id, amount, description, date)
                    
                    tool_outputs.append({
                        "tool_call_id": tool_call.id,
                        "output": result
                    })
            
            # Submit tool outputs
            run = client.beta.threads.runs.submit_tool_outputs(
                thread_id=thread.id,
                run_id=run.id,
                tool_outputs=tool_outputs
            )
        
        elif run.status in ["failed", "cancelled", "expired"]:
            raise HTTPException(status_code=500, detail=f"Assistant run failed: {run.status}")
        
        # Wait before checking again
        time.sleep(1)
    
    if iteration >= max_iterations:
        raise HTTPException(status_code=500, detail="Assistant run timeout")
    
    # Get the assistant's response
    messages = client.beta.threads.messages.list(thread_id=thread.id)
    
    # Get the latest assistant message
    for message in messages.data:
        if message.role == "assistant":
            # Extract text content
            answer = ""
            for content in message.content:
                if content.type == "text":
                    answer = content.text.value
                    break
            
            return {
                "answer": answer,
                "operations": operations
            }
    
    raise HTTPException(status_code=500, detail="No response from assistant")


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.close()
        conn.close()
        return {"status": "healthy", "database": "connected", "agent": "bookkeeper"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


@app.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    """
    Main query endpoint for bookkeeper agent
    Uses OpenAI Assistants API for data entry and transaction viewing
    """
    
    if not request.prompt:
        raise HTTPException(status_code=400, detail="Prompt is required")
    
    # Run the assistant
    result = run_assistant(request.prompt)
    
    return QueryResponse(
        answer=result["answer"],
        operations=result.get("operations", [])
    )


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "RichBooks Bookkeeper Agent",
        "version": "1.0.0",
        "description": "Data entry and transaction management agent using OpenAI Assistants API",
        "endpoints": {
            "health": "/health",
            "query": "/query (POST)"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

