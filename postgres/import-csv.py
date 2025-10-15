#!/usr/bin/env python3
"""
CSV Import Script for RichBooks Ledger
Imports restaurant ledger data from CSV files into PostgreSQL
"""

import os
import sys
import glob
import pandas as pd
import psycopg2
from psycopg2.extras import execute_batch
from datetime import datetime

def get_db_connection():
    """Create database connection using environment variables"""
    try:
        conn = psycopg2.connect(
            host=os.getenv('POSTGRES_HOST', 'localhost'),
            port=os.getenv('POSTGRES_PORT', '5432'),
            database=os.getenv('POSTGRES_DB', 'richbooks'),
            user=os.getenv('POSTGRES_USER', 'richbooks'),
            password=os.getenv('POSTGRES_PASSWORD', 'richbooks123')
        )
        return conn
    except Exception as e:
        print(f"Error connecting to database: {e}")
        sys.exit(1)

def import_csv_file(csv_path, conn):
    """Import a single CSV file into the ledger table"""
    print(f"Processing: {csv_path}")
    
    try:
        # Read CSV file
        df = pd.read_csv(csv_path)
        
        # Validate required columns
        required_columns = ['restaurant_id', 'amount', 'description', 'date']
        missing_columns = [col for col in required_columns if col not in df.columns]
        
        if missing_columns:
            print(f"Warning: Missing columns {missing_columns} in {csv_path}, skipping...")
            return 0
        
        # Clean and prepare data
        df = df[required_columns].copy()
        
        # Convert date to proper format
        df['date'] = pd.to_datetime(df['date']).dt.date
        
        # Remove any rows with missing data
        df = df.dropna()
        
        # Prepare insert query
        insert_query = """
            INSERT INTO ledger (restaurant_id, amount, description, date)
            VALUES (%s, %s, %s, %s)
        """
        
        # Convert dataframe to list of tuples
        records = df.to_records(index=False).tolist()
        
        # Insert data in batches
        cursor = conn.cursor()
        execute_batch(cursor, insert_query, records, page_size=1000)
        conn.commit()
        cursor.close()
        
        row_count = len(records)
        print(f"✓ Imported {row_count} rows from {os.path.basename(csv_path)}")
        return row_count
        
    except Exception as e:
        print(f"Error importing {csv_path}: {e}")
        conn.rollback()
        return 0

def main():
    """Main import function"""
    print("=" * 60)
    print("RichBooks CSV Import Script")
    print("=" * 60)
    
    # Get data directory
    data_dir = os.getenv('DATA_DIR', '/data')
    
    # Find all CSV files
    csv_pattern = os.path.join(data_dir, '*.csv')
    csv_files = glob.glob(csv_pattern)
    
    if not csv_files:
        print(f"No CSV files found in {data_dir}")
        print("Skipping import...")
        sys.exit(0)
    
    print(f"Found {len(csv_files)} CSV file(s) to import")
    print()
    
    # Connect to database
    conn = get_db_connection()
    
    # Clear existing data (optional - remove if you want to keep existing data)
    print("Clearing existing ledger data...")
    cursor = conn.cursor()
    cursor.execute("DELETE FROM ledger")
    conn.commit()
    cursor.close()
    print("✓ Cleared existing data")
    print()
    
    # Import each CSV file
    total_rows = 0
    for csv_file in sorted(csv_files):
        rows_imported = import_csv_file(csv_file, conn)
        total_rows += rows_imported
    
    # Display summary
    print()
    print("=" * 60)
    print(f"Import Complete!")
    print(f"Total rows imported: {total_rows}")
    
    # Show table stats
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM ledger")
    count = cursor.fetchone()[0]
    
    cursor.execute("SELECT MIN(date), MAX(date) FROM ledger")
    date_range = cursor.fetchone()
    
    cursor.execute("SELECT COUNT(DISTINCT restaurant_id) FROM ledger")
    restaurant_count = cursor.fetchone()[0]
    
    print(f"Database row count: {count}")
    print(f"Date range: {date_range[0]} to {date_range[1]}")
    print(f"Restaurants: {restaurant_count}")
    print("=" * 60)
    
    cursor.close()
    conn.close()

if __name__ == "__main__":
    main()

