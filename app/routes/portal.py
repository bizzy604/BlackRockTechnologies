from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from flask_login import login_user, logout_user, login_required, current_user
from datetime import datetime
from app.models import db, User, Transaction, Session, Package, Voucher

bp = Blueprint('portal', __name__, url_prefix='/portal')

@bp.route('/login', methods=['GET', 'POST'])
def login():
    """Client login"""
    if current_user.is_authenticated:
        if hasattr(current_user, 'role'): # Is Admin
            return redirect(url_for('admin.dashboard'))
        return redirect(url_for('portal.dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = request.form.get('remember', False)
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.password == password: # Simple password check for now as per User model
            if not user.is_active:
                flash('Your account has been deactivated.', 'danger')
                return redirect(url_for('portal.login'))
            
            login_user(user, remember=remember)
            user.last_login = datetime.utcnow()
            db.session.commit()
            
            next_page = request.args.get('next')
            return redirect(next_page or url_for('portal.dashboard'))
        else:
            flash('Invalid username or password', 'danger')
    
    return render_template('portal/login.html')

@bp.route('/register', methods=['GET', 'POST'])
def register():
    """Client self-registration and package purchase"""
    if current_user.is_authenticated:
        return redirect(url_for('portal.dashboard'))
    
    packages = Package.query.filter_by(is_active=True).all()
    
    if request.method == 'POST':
        username = request.form.get('username')
        phone = request.form.get('phone')
        package_id = request.form.get('package_id')
        
        # Check if user already exists
        if User.query.filter_by(username=username).first():
            flash('Username already exists. Please login or choose another.', 'warning')
            return redirect(url_for('portal.register'))
            
        package = Package.query.get_or_404(package_id)
        
        # Create new user
        # Note: In a real flow, you might want to wait for payment, 
        # but for hotspot, we create the user first as 'inactive' or with 0 time.
        user = User(
            username=username,
            password=username, # Default password is username for hotspot simplicity
            phone=phone,
            is_active=False # Inactive until payment
        )
        db.session.add(user)
        db.session.flush() # Get user ID
        
        # Try to create disabled user in MikroTik
        try:
            from app.routes.api import get_mikrotik_api
            api = get_mikrotik_api()
            # Create user with minimal time and disabled
            api.add_hotspot_user(username, username, profile='default', limit_uptime='1m', comment='Self-Reg Pending')
            api.disable_user(username)
        except Exception as e:
            current_app.logger.warning(f"Initial MikroTik sync failed during registration: {str(e)}")

        # Create pending transaction
        transaction = Transaction(
            user_id=user.id,
            package_id=package.id,
            transaction_type='purchase',
            amount=package.price,
            payment_method='mpesa',
            status='pending',
            created_by=None # System
        )
        db.session.add(transaction)
        db.session.flush()
        
        try:
            from app.mpesa_utils import MpesaAPI
            mpesa = MpesaAPI()
            
            # Initiate STK Push
            response = mpesa.stk_push(
                phone_number=phone,
                amount=package.price,
                account_reference=f"Reg {user.username}",
                transaction_desc=f"Registration {package.name}"
            )
            
            transaction.mpesa_request_id = response.get('CheckoutRequestID')
            db.session.commit()
            
            flash(f'Registration successful! STK Push sent to {phone}. Once paid, your internet will be activated.', 'success')
            return render_template('portal/payment_pending.html', username=username, phone=phone, package=package)
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error initiating payment: {str(e)}', 'danger')
            current_app.logger.error(f'Registration Error: {str(e)}')
            
    return render_template('portal/register.html', packages=packages)

@bp.route('/check-status/<username>')
def check_status(username):
    """Check if payment for a new user is completed"""
    user = User.query.filter_by(username=username).first()
    if not user:
        return {'status': 'not_found'}, 404
        
    last_transaction = Transaction.query.filter_by(user_id=user.id).order_by(Transaction.created_at.desc()).first()
    
    status = 'pending'
    if last_transaction and last_transaction.status == 'completed':
        status = 'completed'
    elif last_transaction and last_transaction.status == 'failed':
        status = 'failed'
        
    return {'status': status}

@bp.route('/auto-login/<username>')
def auto_login(username):
    """Auto-login user after successful registration and payment"""
    user = User.query.filter_by(username=username).first()
    if not user:
        flash('User not found', 'danger')
        return redirect(url_for('portal.login'))
        
    # Check if payment was actually made
    last_transaction = Transaction.query.filter_by(user_id=user.id).order_by(Transaction.created_at.desc()).first()
    if not last_transaction or last_transaction.status != 'completed':
        flash('Payment not yet confirmed. Please wait or login manually.', 'warning')
        return redirect(url_for('portal.login'))

    # Log the user in
    login_user(user)
    user.last_login = datetime.utcnow()
    db.session.commit()
    
    flash('Payment confirmed! Welcome to the WiFi service.', 'success')
    return redirect(url_for('portal.dashboard'))

@bp.route('/dashboard')
@login_required
def dashboard():
    """Client dashboard"""
    if hasattr(current_user, 'role'): # Redirect admin
        return redirect(url_for('admin.dashboard'))
        
    # Get user data
    sessions = Session.query.filter_by(user_id=current_user.id).order_by(Session.start_time.desc()).limit(5).all()
    transactions = Transaction.query.filter_by(user_id=current_user.id).order_by(Transaction.created_at.desc()).limit(5).all()
    
    return render_template('portal/dashboard.html', 
                         sessions=sessions, 
                         transactions=transactions)

@bp.route('/logout')
@login_required
def logout():
    """Client logout"""
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('portal.login'))

@bp.route('/buy', methods=['GET', 'POST'])
@login_required
def buy_package():
    """Buy/View packages"""
    if hasattr(current_user, 'role'):
        return redirect(url_for('admin.dashboard'))
        
    packages = Package.query.filter_by(is_active=True).all()
    
    if request.method == 'POST':
        package_id = request.form.get('package_id')
        phone = request.form.get('phone')
        
        package = Package.query.get_or_404(package_id)
        
        # Create pending transaction
        transaction = Transaction(
            user_id=current_user.id,
            package_id=package.id,
            transaction_type='purchase',
            amount=package.price,
            payment_method='mpesa',
            status='pending',
            created_by=None # System
        )
        db.session.add(transaction)
        db.session.flush() # Get ID
        
        try:
            from app.mpesa_utils import MpesaAPI
            mpesa = MpesaAPI()
            
            # Format phone number 
            # (Assuming user enters 07XX... or 254...)
            # MpesaAPI handles formatting
            
            # Initiate STK Push
            response = mpesa.stk_push(
                phone_number=phone,
                amount=package.price,
                account_reference=f"Pkg {package.id}",
                transaction_desc=f"Buy {package.name}"
            )
            
            # Save checkout request ID for callback matching
            transaction.mpesa_request_id = response.get('CheckoutRequestID')
            transaction.reference = response.get('MerchantRequestID') # Store merchant ID too if needed
            db.session.commit()
            
            flash(f'STK Push sent to {phone}. Please enter your PIN to complete the purchase of {package.name}.', 'info')
            return redirect(url_for('portal.dashboard'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Failed to initiate M-Pesa payment: {str(e)}', 'danger')
            current_app.logger.error(f'M-Pesa Error: {str(e)}')
            
    return render_template('portal/buy_package.html', packages=packages)

@bp.route('/redeem', methods=['GET', 'POST'])
@login_required
def redeem_voucher():
    """Redeem voucher code"""
    if hasattr(current_user, 'role'):
        return redirect(url_for('admin.dashboard'))
        
    if request.method == 'POST':
        code = request.form.get('code', '').strip().upper()
        
        voucher = Voucher.query.filter_by(code=code, is_used=False).first()
        
        if voucher:
            # Check expiration
            if voucher.expires_at and voucher.expires_at < datetime.utcnow():
                flash('This voucher has expired.', 'danger')
                return redirect(url_for('portal.redeem_voucher'))
                
            # Redeem logic
            try:
                # Add time to user
                current_user.add_time(voucher.package.duration_hours, voucher.package_id)
                
                # Update voucher status
                voucher.is_used = True
                voucher.used_by = current_user.id
                voucher.used_at = datetime.utcnow()
                
                # Create transaction record
                transaction = Transaction(
                    user_id=current_user.id,
                    package_id=voucher.package_id,
                    transaction_type='voucher_redemption',
                    amount=0, # Or voucher value? Usually 0 cash flow for redemption, but value exists
                    payment_method='voucher',
                    reference=f'Voucher: {code}',
                    created_by=None # System
                )
                db.session.add(transaction)
                
                # Update MikroTik
                from app.routes.users import get_mikrotik_api
                try:
                    api = get_mikrotik_api()
                    time_limit = api.format_time_limit(current_user.total_time_hours)
                    # Also enable user if disabled
                    api.enable_user(current_user.username)
                    api.update_hotspot_user(current_user.username, **{'limit-uptime': time_limit})
                    current_user.last_sync = datetime.utcnow()
                except Exception as e:
                    flash(f'Voucher redeemed but MikroTik sync failed: {str(e)}', 'warning')
                
                db.session.commit()
                flash(f'Voucher redeemed successfully! Added {voucher.package.duration_hours} hours.', 'success')
                return redirect(url_for('portal.dashboard'))
                
            except Exception as e:
                db.session.rollback()
                flash(f'Error redeeming voucher: {str(e)}', 'danger')
        else:
            flash('Invalid or used voucher code.', 'danger')
            
    return render_template('portal/redeem_voucher.html')

@bp.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    """Client settings"""
    if hasattr(current_user, 'role'):
        return redirect(url_for('admin.dashboard'))
        
    if request.method == 'POST':
        current_user.email = request.form.get('email')
        current_user.phone = request.form.get('phone')
        
        new_password = request.form.get('new_password')
        if new_password:
            current_user.password = new_password
            # Update MikroTik password
            from app.routes.users import get_mikrotik_api
            try:
                api = get_mikrotik_api()
                api.update_hotspot_user(current_user.username, password=new_password)
            except Exception as e:
                flash(f'Password changed but MikroTik sync failed: {str(e)}', 'warning')
        
        db.session.commit()
        flash('Settings updated successfully.', 'success')
        return redirect(url_for('portal.settings'))
        
    return render_template('portal/settings.html')
