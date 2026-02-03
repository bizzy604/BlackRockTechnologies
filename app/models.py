from datetime import datetime, timedelta
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
import secrets
import string

db = SQLAlchemy()

class Admin(UserMixin, db.Model):
    """Admin user model"""
    __tablename__ = 'admins'
    
    def get_id(self):
        return f"admin-{self.id}"
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120))
    role = db.Column(db.String(20), default='admin')  # admin, superadmin
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def __repr__(self):
        return f'<Admin {self.username}>'

class Package(db.Model):
    """Internet package/plan model"""
    __tablename__ = 'packages'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    duration_hours = db.Column(db.Integer, nullable=False)  # Duration in hours
    price = db.Column(db.Float, nullable=False)
    bandwidth_limit = db.Column(db.String(50))  # e.g., "2M/2M", "5M/10M"
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    users = db.relationship('User', backref='package', lazy='dynamic')
    vouchers = db.relationship('Voucher', backref='package', lazy='dynamic')
    
    def get_duration_display(self):
        """Return human-readable duration"""
        if self.duration_hours < 24:
            return f"{self.duration_hours} Hour{'s' if self.duration_hours > 1 else ''}"
        days = self.duration_hours // 24
        return f"{days} Day{'s' if days > 1 else ''}"
    
    def __repr__(self):
        return f'<Package {self.name}>'

class User(UserMixin, db.Model):
    """WiFi user/customer model"""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    phone = db.Column(db.String(20))
    full_name = db.Column(db.String(120))
    
    # Package details
    package_id = db.Column(db.Integer, db.ForeignKey('packages.id'))
    
    # Time tracking
    total_time_hours = db.Column(db.Integer, default=0)  # Total purchased time
    used_time_minutes = db.Column(db.Integer, default=0)  # Time used
    expires_at = db.Column(db.DateTime)
    
    # Account status
    is_active = db.Column(db.Boolean, default=True)
    is_online = db.Column(db.Boolean, default=False)
    
    # MikroTik sync
    mikrotik_id = db.Column(db.String(50))  # MikroTik internal ID
    last_sync = db.Column(db.DateTime)
    
    # Metadata
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('admins.id'))
    last_login = db.Column(db.DateTime)
    mac_address = db.Column(db.String(20))
    ip_address = db.Column(db.String(20))
    
    # Relationships
    sessions = db.relationship('Session', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    transactions = db.relationship('Transaction', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    
    def get_remaining_time_hours(self):
        """Calculate remaining time in hours"""
        if not self.expires_at or datetime.utcnow() > self.expires_at:
            return 0
        remaining = self.total_time_hours - (self.used_time_minutes / 60)
        return max(0, remaining)
    
    def is_expired(self):
        """Check if user account has expired"""
        if not self.expires_at:
            return True
        return datetime.utcnow() > self.expires_at
    
    def add_time(self, hours, package_id=None):
        """Add time to user account"""
        self.total_time_hours += hours
        if self.expires_at and self.expires_at > datetime.utcnow():
            self.expires_at += timedelta(hours=hours)
        else:
            self.expires_at = datetime.utcnow() + timedelta(hours=hours)
        
        if package_id:
            self.package_id = package_id
        
        self.is_active = True
    
    def get_id(self):
        return f"user-{self.id}"

    def __repr__(self):
        return f'<User {self.username}>'

class Voucher(db.Model):
    """Voucher/code model for pre-paid access"""
    __tablename__ = 'vouchers'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    package_id = db.Column(db.Integer, db.ForeignKey('packages.id'), nullable=False)
    
    # Status
    is_used = db.Column(db.Boolean, default=False)
    used_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    used_at = db.Column(db.DateTime)
    
    # Metadata
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('admins.id'))
    expires_at = db.Column(db.DateTime)  # Voucher expiry (not user expiry)
    batch_id = db.Column(db.String(50))  # For bulk generation
    
    @staticmethod
    def generate_code(length=12):
        """Generate a random voucher code"""
        characters = string.ascii_uppercase + string.digits
        # Remove confusing characters
        characters = characters.replace('O', '').replace('0', '').replace('I', '').replace('1', '')
        return ''.join(secrets.choice(characters) for _ in range(length))
    
    def __repr__(self):
        return f'<Voucher {self.code}>'

class Session(db.Model):
    """User session tracking"""
    __tablename__ = 'sessions'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    # Session details
    mikrotik_session_id = db.Column(db.String(50))
    mac_address = db.Column(db.String(20))
    ip_address = db.Column(db.String(20))
    
    # Time tracking
    start_time = db.Column(db.DateTime, default=datetime.utcnow)
    end_time = db.Column(db.DateTime)
    duration_minutes = db.Column(db.Integer, default=0)
    
    # Data usage
    bytes_in = db.Column(db.BigInteger, default=0)
    bytes_out = db.Column(db.BigInteger, default=0)
    
    # Status
    is_active = db.Column(db.Boolean, default=True)
    disconnect_reason = db.Column(db.String(100))
    
    def get_duration_display(self):
        """Return human-readable duration"""
        if self.duration_minutes < 60:
            return f"{self.duration_minutes} min"
        hours = self.duration_minutes // 60
        minutes = self.duration_minutes % 60
        return f"{hours}h {minutes}m"
    
    def get_data_usage_display(self):
        """Return human-readable data usage"""
        total_bytes = self.bytes_in + self.bytes_out
        if total_bytes < 1024:
            return f"{total_bytes} B"
        elif total_bytes < 1024 * 1024:
            return f"{total_bytes / 1024:.2f} KB"
        elif total_bytes < 1024 * 1024 * 1024:
            return f"{total_bytes / (1024 * 1024):.2f} MB"
        else:
            return f"{total_bytes / (1024 * 1024 * 1024):.2f} GB"
    
    def __repr__(self):
        return f'<Session {self.id} - User {self.user_id}>'

class Transaction(db.Model):
    """Financial transactions"""
    __tablename__ = 'transactions'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    package_id = db.Column(db.Integer, db.ForeignKey('packages.id'))
    package = db.relationship('Package')
    
    # Transaction details
    transaction_type = db.Column(db.String(20))  # purchase, refund, adjustment
    amount = db.Column(db.Float, nullable=False)
    payment_method = db.Column(db.String(50))  # cash, mpesa, card, etc.
    reference = db.Column(db.String(100))  # Payment reference number (M-Pesa Receipt Number)
    mpesa_request_id = db.Column(db.String(100), index=True)  # checkoutRequestID from STK Push
    status = db.Column(db.String(20), default='completed')  # pending, completed, failed
    
    # Metadata
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('admins.id'))
    notes = db.Column(db.Text)
    
    def __repr__(self):
        return f'<Transaction {self.id} - {self.amount}>'

class SystemLog(db.Model):
    """System activity logs"""
    __tablename__ = 'system_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey('admins.id'))
    action = db.Column(db.String(100), nullable=False)
    target_type = db.Column(db.String(50))  # user, package, voucher, etc.
    target_id = db.Column(db.Integer)
    details = db.Column(db.Text)
    ip_address = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Log {self.action}>'