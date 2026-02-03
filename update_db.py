import sqlite3
import os

db_path = os.path.join("instance", "wifi_billing.db")

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

try:
    print("Checking transactions table...")
    # Check if columns exist (simple check by trying to select)
    columns = [row[1] for row in cursor.execute("PRAGMA table_info(transactions)")]
    
    if 'status' not in columns:
        print("Adding 'status' column...")
        cursor.execute("ALTER TABLE transactions ADD COLUMN status VARCHAR(20) DEFAULT 'completed'")
    else:
        print("'status' column exists.")
        
    if 'mpesa_request_id' not in columns:
        print("Adding 'mpesa_request_id' column...")
        cursor.execute("ALTER TABLE transactions ADD COLUMN mpesa_request_id VARCHAR(100)")
        cursor.execute("CREATE INDEX ix_transactions_mpesa_request_id ON transactions (mpesa_request_id)")
    else:
        print("'mpesa_request_id' column exists.")

    conn.commit()
    print("Database updated successfully.")

except Exception as e:
    print(f"Error updating database: {e}")
    conn.rollback()
finally:
    conn.close()
