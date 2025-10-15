"""
CFO Agent - Financial Insights Agent
Uses OpenAI Assistants API with function calling for SQL queries
"""

import os
import json
import time
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import psycopg2
from openai import OpenAI

# Initialize FastAPI app
app = FastAPI(title="RichBooks CFO Agent", version="1.0.0")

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
    """Request model for CFO queries"""
    prompt: str


class QueryResponse(BaseModel):
    """Response model for CFO responses"""
    answer: str
    sql_queries: Optional[list] = []


def get_db_connection():
    """Create database connection"""
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        return conn
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database connection error: {str(e)}")


def execute_sql_query(sql: str) -> str:
    """
    Execute SQL query and return results as JSON string
    This function is called by the OpenAI Assistant
    """
    
    # Safety check - only allow SELECT queries
    sql_upper = sql.upper().strip()
    if not sql_upper.startswith("SELECT"):
        return json.dumps({"error": "Only SELECT queries are allowed"})
    
    # Additional safety checks
    dangerous_keywords = ["DROP", "DELETE", "UPDATE", "INSERT", "TRUNCATE", "ALTER", "CREATE"]
    if any(keyword in sql_upper for keyword in dangerous_keywords):
        return json.dumps({"error": "Query contains forbidden operations"})
    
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


def get_or_create_assistant():
    """Get or create the CFO Assistant"""
    global ASSISTANT_ID
    
    if ASSISTANT_ID:
        return ASSISTANT_ID
    
    # Define the SQL query function for the assistant
    tools = [{
        "type": "function",
        "function": {
            "name": "execute_sql_query",
            "description": "Execute a SQL query on the ledger database and return results. Use this to analyze financial data, calculate aggregates, and retrieve transaction information.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "The SQL SELECT query to execute. Only SELECT queries are allowed. The ledger table has columns: id, restaurant_id, amount (positive=revenue, negative=expenses), description, date, updated_at."
                    }
                },
                "required": ["sql"]
            }
        }
    }]
    
    # Create the assistant
    assistant = client.beta.assistants.create(
        name="RichBooks CFO",
        instructions="""You are a CFO (Chief Financial Officer) for restaurant businesses. 
        You analyze financial data from the ledger database to provide insights.
        
        The ledger table contains:
        - id: unique transaction ID
        - restaurant_id: restaurant identifier
        - amount: transaction amount (positive = revenue, negative = expenses)
        - description: transaction description
        - date: transaction date
        - updated_at: last update timestamp
        
        When asked financial questions:
        1. Use the execute_sql_query function to query the database
        2. Analyze the results
        3. Provide clear, business-focused insights
        4. Use proper financial terminology
        5. Include relevant metrics (totals, averages, trends)
        
        Example queries you can answer:
        - "What is the monthly revenue?"
        - "Calculate net profit for restaurant 1"
        - "Show expense breakdown by category"
        - "Compare revenue across restaurants"
        
        Always be professional and provide actionable financial insights.""",
        model="gpt-4o",
        tools=tools
    )
    
    ASSISTANT_ID = assistant.id
    return ASSISTANT_ID


def run_assistant(prompt: str) -> dict:
    """
    Run the assistant with the given prompt
    Handles function calling for SQL queries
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
    
    sql_queries = []
    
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
                
                if function_name == "execute_sql_query":
                    sql = arguments.get("sql", "")
                    sql_queries.append(sql)
                    
                    # Execute the SQL query
                    result = execute_sql_query(sql)
                    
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
                "sql_queries": sql_queries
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
        return {"status": "healthy", "database": "connected", "agent": "cfo"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


@app.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    """
    Main query endpoint for CFO agent
    Uses OpenAI Assistants API to answer financial questions
    """
    
    if not request.prompt:
        raise HTTPException(status_code=400, detail="Prompt is required")
    
    # Run the assistant
    result = run_assistant(request.prompt)
    
    return QueryResponse(
        answer=result["answer"],
        sql_queries=result.get("sql_queries", [])
    )


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "RichBooks CFO Agent",
        "version": "1.0.0",
        "description": "Financial insights agent using OpenAI Assistants API",
        "endpoints": {
            "health": "/health",
            "query": "/query (POST)"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

