"""
MCP Service - Natural Language to SQL Query Router
Connects to Postgres and uses OpenAI to translate natural language to SQL
"""

import os
import json
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import psycopg2
from openai import OpenAI

# Initialize FastAPI app
app = FastAPI(title="RichBooks MCP Service", version="1.0.0")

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


class QueryRequest(BaseModel):
    """Request model for natural language queries"""
    prompt: str
    max_rows: Optional[int] = 100


class QueryResponse(BaseModel):
    """Response model for query results"""
    sql: str
    results: list
    row_count: int


def get_db_connection():
    """Create database connection"""
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        return conn
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database connection error: {str(e)}")


def generate_sql(prompt: str) -> str:
    """
    Use OpenAI to translate natural language to SQL
    Simple approach using GPT-4o with schema context
    """
    
    schema_context = """
    You are a SQL expert. Convert natural language questions to PostgreSQL queries.
    
    Database Schema:
    Table: ledger
    Columns:
    - id (serial, primary key)
    - restaurant_id (integer)
    - amount (decimal) - positive for revenue, negative for expenses
    - description (text)
    - date (date)
    - updated_at (timestamp)
    
    Rules:
    - Only generate SELECT queries (no INSERT, UPDATE, DELETE)
    - Use proper PostgreSQL syntax
    - Return ONLY the SQL query, no explanations
    - Limit results to 100 rows unless specified
    - Use proper aggregate functions (SUM, AVG, COUNT, etc.)
    """
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": schema_context},
                {"role": "user", "content": f"Convert to SQL: {prompt}"}
            ],
            temperature=0.1,
            max_tokens=500
        )
        
        sql = response.choices[0].message.content.strip()
        
        # Clean up the SQL (remove markdown code blocks if present)
        sql = sql.replace("```sql", "").replace("```", "").strip()
        
        return sql
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OpenAI error: {str(e)}")


def execute_sql(sql: str) -> list:
    """Execute SQL query and return results"""
    
    # Safety check - only allow SELECT queries
    sql_upper = sql.upper().strip()
    if not sql_upper.startswith("SELECT"):
        raise HTTPException(status_code=400, detail="Only SELECT queries are allowed")
    
    # Additional safety - check for dangerous keywords
    dangerous_keywords = ["DROP", "DELETE", "UPDATE", "INSERT", "TRUNCATE", "ALTER", "CREATE"]
    if any(keyword in sql_upper for keyword in dangerous_keywords):
        raise HTTPException(status_code=400, detail="Query contains forbidden operations")
    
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
        
        return result_list
        
    except Exception as e:
        if conn:
            conn.close()
        raise HTTPException(status_code=500, detail=f"SQL execution error: {str(e)}")


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.close()
        conn.close()
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


@app.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    """
    Main query endpoint
    Translates natural language to SQL and executes it
    """
    
    if not request.prompt:
        raise HTTPException(status_code=400, detail="Prompt is required")
    
    # Generate SQL from natural language
    sql = generate_sql(request.prompt)
    
    # Execute the SQL query
    results = execute_sql(sql)
    
    return QueryResponse(
        sql=sql,
        results=results,
        row_count=len(results)
    )


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "RichBooks MCP Service",
        "version": "1.0.0",
        "endpoints": {
            "health": "/health",
            "query": "/query (POST)"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

