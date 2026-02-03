import os
from datetime import timedelta

# Get absolute path to project root - works with Flask reloader
basedir = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))

# Ensure instance directory exists
instance_path = os.path.join(basedir, 'instance')
if not os.path.exists(instance_path):
    os.makedirs(instance_path)

class Config:
    """Base configuration"""
    SECRET_KEY = os.environ.get('SECRET_KEY')
    
    # Use absolute path for database to work correctly with Flask reloader
    db_path = os.path.join(basedir, 'instance', 'wifi_billing.db')
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or f'sqlite:///{db_path}'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # MikroTik Configuration
    MIKROTIK_HOST = os.environ.get('MIKROTIK_HOST', '192.168.88.1')
    MIKROTIK_USERNAME = os.environ.get('MIKROTIK_USERNAME', 'admin')
    MIKROTIK_PASSWORD = os.environ.get('MIKROTIK_PASSWORD', '')
    MIKROTIK_PORT = int(os.environ.get('MIKROTIK_PORT', '443'))
    MIKROTIK_USE_SSL = os.environ.get('MIKROTIK_USE_SSL', 'True').lower() == 'true'
    
    # M-Pesa Configuration (Daraja API)
    MPESA_CONSUMER_KEY = os.environ.get('MPESA_CONSUMER_KEY')
    MPESA_CONSUMER_SECRET = os.environ.get('MPESA_CONSUMER_SECRET')
    MPESA_PASSKEY = os.environ.get('MPESA_PASSKEY')
    MPESA_SHORTCODE = os.environ.get('MPESA_SHORTCODE')
    MPESA_CALLBACK_URL = os.environ.get('MPESA_CALLBACK_URL')
    MPESA_ENV = os.environ.get('MPESA_ENV') # sandbox or production
    
    # Session Configuration
    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = False  # Set to True in production with HTTPS
    
    # Pagination
    USERS_PER_PAGE = 20
    SESSIONS_PER_PAGE = 50
    TRANSACTIONS_PER_PAGE = 50
    
    # Monitoring
    MONITOR_INTERVAL = 60  # Check active sessions every 60 seconds
    
    # Default Packages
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

class DevelopmentConfig(Config):
    """Development configuration"""
    DEBUG = True
    TESTING = False

class ProductionConfig(Config):
    """Production configuration"""
    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = True

class TestingConfig(Config):
    """Testing configuration"""
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}