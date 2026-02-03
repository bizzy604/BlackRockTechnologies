import sqlite3
from datetime import datetime

# Default packages data
DEFAULT_PACKAGES = [
    {'name': '1 Hour', 'duration_hours': 1, 'price': 50, 'bandwidth': '2M/2M'},
    {'name': '3 Hours', 'duration_hours': 3, 'price': 100, 'bandwidth': '3M/3M'},
    {'name': '6 Hours', 'duration_hours': 6, 'price': 150, 'bandwidth': '4M/4M'},
    {'name': '12 Hours', 'duration_hours': 12, 'price': 250, 'bandwidth': '5M/5M'},
    {'name': '24 Hours', 'duration_hours': 24, 'price': 400, 'bandwidth': '6M/6M'},
    {'name': '3 Days', 'duration_hours': 72, 'price': 1000, 'bandwidth': '8M/8M'},
    {'name': '7 Days', 'duration_hours': 168, 'price': 2000, 'bandwidth': '10M/10M'},
    {'name': '30 Days', 'duration_hours': 720, 'price': 5000, 'bandwidth': '15M/15M'},
]

# Connect to database
conn = sqlite3.connect('instance/wifi_billing.db')
cursor = conn.cursor()

# Check if packages already exist
cursor.execute("SELECT COUNT(*) FROM packages")
existing_count = cursor.fetchone()[0]

if existing_count > 0:
    print(f"Packages already exist ({existing_count} packages found). Skipping initialization.")
else:
    # Insert packages
    now = datetime.utcnow().isoformat()
    for pkg in DEFAULT_PACKAGES:
        cursor.execute("""
            INSERT INTO packages (name, description, duration_hours, price, bandwidth_limit, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            pkg['name'],
            f"{pkg['name']} internet package",
            pkg['duration_hours'],
            pkg['price'],
            pkg['bandwidth'],
            1,  # is_active = True
            now,
            now
        ))
    
    conn.commit()
    print(f"Successfully created {len(DEFAULT_PACKAGES)} default packages!")

# List all packages
cursor.execute("SELECT name, price, duration_hours, bandwidth_limit FROM packages")
packages = cursor.fetchall()
print(f"\nCurrent packages in database:")
for pkg in packages:
    print(f"  - {pkg[0]}: {pkg[1]} KSh, {pkg[2]}h, {pkg[3]}")

conn.close()
