#!/usr/bin/env python3
import os
from dotenv import load_dotenv

load_dotenv()
from app import create_app, db
from app.models import User, Admin, Package, Session, Transaction, Voucher, SystemLog
from app.monitoring import MonitoringService

app = create_app(os.getenv('FLASK_ENV') or 'development')

@app.shell_context_processor
def make_shell_context():
    """Make database models available in flask shell"""
    return {
        'db': db,
        'User': User,
        'Admin': Admin,
        'Package': Package,
        'Session': Session,
        'Transaction': Transaction,
        'Voucher': Voucher,
        'SystemLog': SystemLog
    }

@app.cli.command()
def init_db():
    """Initialize the database"""
    db.create_all()
    print("Database tables created")

@app.cli.command()
def create_admin():
    """Create a new admin user"""
    import getpass
    
    username = input("Username: ")
    email = input("Email: ")
    password = getpass.getpass("Password: ")
    full_name = input("Full Name: ")
    
    admin = Admin(
        username=username,
        email=email,
        full_name=full_name,
        role='superadmin'
    )
    admin.set_password(password)
    
    db.session.add(admin)
    db.session.commit()
    
    print(f"Admin user '{username}' created successfully!")

@app.cli.command()
def init_packages():
    """Initialize default packages"""
    if Package.query.count() > 0:
        print("Packages already exist")
        return
    
    for pkg_data in app.config['DEFAULT_PACKAGES']:
        package = Package(**pkg_data)
        db.session.add(package)
    
    db.session.commit()
    print(f"Created {len(app.config['DEFAULT_PACKAGES'])} default packages")

if __name__ == '__main__':
    # Start monitoring service only when running the web server
    monitor = MonitoringService(app)
    monitor.start()
    
    try:
        # Disable reloader to prevent database path issues in development
        app.run(host='0.0.0.0', port=5000, debug=True, use_reloader=False)
    except (KeyboardInterrupt, SystemExit):
        if monitor:
            monitor.stop()