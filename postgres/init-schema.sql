-- RichBooks Ledger Database Schema
-- This script creates the ledger table for storing restaurant transaction data

-- Create ledger table
CREATE TABLE IF NOT EXISTS ledger (
    id SERIAL PRIMARY KEY,
    restaurant_id INTEGER NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    description TEXT NOT NULL,
    date DATE NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    -- Indexes for common queries
    CONSTRAINT amount_check CHECK (amount IS NOT NULL)
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_ledger_restaurant_id ON ledger(restaurant_id);
CREATE INDEX IF NOT EXISTS idx_ledger_date ON ledger(date);
CREATE INDEX IF NOT EXISTS idx_ledger_updated_at ON ledger(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_ledger_restaurant_date ON ledger(restaurant_id, date);

-- Create a function to automatically update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Create trigger to call the function
CREATE TRIGGER update_ledger_updated_at 
    BEFORE UPDATE ON ledger
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Grant permissions
GRANT ALL PRIVILEGES ON TABLE ledger TO richbooks;
GRANT ALL PRIVILEGES ON SEQUENCE ledger_id_seq TO richbooks;

-- Insert a sample record for testing (optional)
INSERT INTO ledger (restaurant_id, amount, description, date)
VALUES (1, 100.00, 'Sample transaction - will be replaced by CSV import', CURRENT_DATE);

-- Display table info
\d ledger

