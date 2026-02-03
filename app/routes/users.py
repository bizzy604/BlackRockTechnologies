from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app, jsonify
from flask_login import login_required, current_user
from sqlalchemy import desc, or_
from datetime import datetime, timedelta
from app.models import db, User, Package, Transaction, Session, SystemLog, Voucher
from app.mikrotik_api import MikroTikAPI
import secrets
import string

bp = Blueprint('users', __name__, url_prefix='/users')

def get_mikrotik_api():
    """Get MikroTik API instance"""
    return MikroTikAPI(
        host=current_app.config['MIKROTIK_HOST'],
        username=current_app.config['MIKROTIK_USERNAME'],
        password=current_app.config['MIKROTIK_PASSWORD'],
        port=current_app.config['MIKROTIK_PORT'],
        use_ssl=current_app.config['MIKROTIK_USE_SSL']
    )

def generate_username(prefix='user'):
    """Generate a unique username"""
    while True:
        username = f"{prefix}{secrets.randbelow(999999):06d}"
        if not User.query.filter_by(username=username).first():
            return username

def generate_password(length=8):
    """Generate a random password"""
    characters = string.ascii_letters + string.digits
    return ''.join(secrets.choice(characters) for _ in range(length))

@bp.route('/')
@login_required
def list_users():
    """List all users"""
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    status = request.args.get('status', 'all')
    
    query = User.query
    
    # Apply search filter
    if search:
        query = query.filter(
            or_(
                User.username.contains(search),
                User.full_name.contains(search),
                User.email.contains(search),
                User.phone.contains(search)
            )
        )
    
    # Apply status filter
    if status == 'active':
        query = query.filter_by(is_active=True)
    elif status == 'inactive':
        query = query.filter_by(is_active=False)
    elif status == 'online':
        query = query.filter_by(is_online=True)
    elif status == 'expired':
        query = query.filter(User.expires_at < datetime.utcnow())
    
    users = query.order_by(desc(User.created_at)).paginate(
        page=page, per_page=current_app.config['USERS_PER_PAGE'], error_out=False
    )
    
    return render_template('admin/users/list.html', users=users, search=search, status=status)

@bp.route('/add', methods=['GET', 'POST'])
@login_required
def add_user():
    """Add new user"""
    packages = Package.query.filter_by(is_active=True).all()
    
    if request.method == 'POST':
        # Get form data
        username = request.form.get('username') or generate_username()
        password = request.form.get('password') or generate_password()
        full_name = request.form.get('full_name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        package_id = request.form.get('package_id', type=int)
        auto_generate = request.form.get('auto_generate') == 'on'
        
        # Validate
        if User.query.filter_by(username=username).first():
            flash('Username already exists', 'danger')
            return redirect(url_for('users.add_user'))
        
        if not package_id:
            flash('Please select a package', 'danger')
            return redirect(url_for('users.add_user'))
        
        package = Package.query.get_or_404(package_id)
        
        # Create user in database
        user = User(
            username=username,
            password=password,
            full_name=full_name,
            email=email,
            phone=phone,
            package_id=package_id,
            total_time_hours=package.duration_hours,
            expires_at=datetime.utcnow() + timedelta(hours=package.duration_hours),
            created_by=current_user.id,
            is_active=True
        )
        
        db.session.add(user)
        db.session.flush()
        
        # Create transaction record
        transaction = Transaction(
            user_id=user.id,
            package_id=package_id,
            transaction_type='purchase',
            amount=package.price,
            payment_method=request.form.get('payment_method', 'cash'),
            created_by=current_user.id
        )
        db.session.add(transaction)
        
        # Create user in MikroTik
        try:
            api = get_mikrotik_api()
            
            # Create or get profile
            profile_name = f"Package_{package.id}"
            time_limit = api.format_time_limit(package.duration_hours)
            
            result = api.add_hotspot_user(
                username=username,
                password=password,
                profile='default',  # Use default profile or create custom
                limit_uptime=time_limit,
                comment=f"Package: {package.name}"
            )
            
            if result:
                user.mikrotik_id = result.get('.id') if isinstance(result, dict) else None
                user.last_sync = datetime.utcnow()
                flash(f'User {username} created successfully in MikroTik', 'success')
            else:
                flash(f'User created in database but failed to sync with MikroTik', 'warning')
        
        except Exception as e:
            flash(f'User created in database but MikroTik sync failed: {str(e)}', 'warning')
        
        # Log the action
        log = SystemLog(
            admin_id=current_user.id,
            action='create_user',
            target_type='user',
            target_id=user.id,
            details=f'Created user: {username}'
        )
        db.session.add(log)
        db.session.commit()
        
        flash(f'User created successfully. Username: {username}, Password: {password}', 'success')
        return redirect(url_for('users.view_user', user_id=user.id))
    
    return render_template('admin/users/add.html', packages=packages)

@bp.route('/<int:user_id>')
@login_required
def view_user(user_id):
    """View user details"""
    user = User.query.get_or_404(user_id)
    
    # Get user sessions
    sessions = Session.query.filter_by(user_id=user_id).order_by(desc(Session.start_time)).limit(10).all()
    
    # Get user transactions
    transactions = Transaction.query.filter_by(user_id=user_id).order_by(desc(Transaction.created_at)).all()
    
    # Get active session from MikroTik
    mikrotik_session = None
    try:
        api = get_mikrotik_api()
        mikrotik_session = api.get_session_details(user.username)
    except Exception as e:
        pass
    
    return render_template('admin/users/view.html',
                         user=user,
                         sessions=sessions,
                         transactions=transactions,
                         mikrotik_session=mikrotik_session)

@bp.route('/<int:user_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_user(user_id):
    """Edit user details"""
    user = User.query.get_or_404(user_id)
    packages = Package.query.filter_by(is_active=True).all()
    
    if request.method == 'POST':
        user.full_name = request.form.get('full_name')
        user.email = request.form.get('email')
        user.phone = request.form.get('phone')
        
        # Update password if provided
        new_password = request.form.get('new_password')
        if new_password:
            user.password = new_password
            
            # Update in MikroTik
            try:
                api = get_mikrotik_api()
                api.update_hotspot_user(user.username, password=new_password)
            except Exception as e:
                flash(f'Password updated in database but failed in MikroTik: {str(e)}', 'warning')
        
        db.session.commit()
        
        # Log the action
        log = SystemLog(
            admin_id=current_user.id,
            action='update_user',
            target_type='user',
            target_id=user.id,
            details=f'Updated user: {user.username}'
        )
        db.session.add(log)
        db.session.commit()
        
        flash('User updated successfully', 'success')
        return redirect(url_for('users.view_user', user_id=user.id))
    
    return render_template('admin/users/edit.html', user=user, packages=packages)

@bp.route('/<int:user_id>/add-time', methods=['POST'])
@login_required
def add_time(user_id):
    """Add time to user account"""
    user = User.query.get_or_404(user_id)
    package_id = request.form.get('package_id', type=int)
    
    if not package_id:
        flash('Please select a package', 'danger')
        return redirect(url_for('users.view_user', user_id=user_id))
    
    package = Package.query.get_or_404(package_id)
    
    # Add time to user
    user.add_time(package.duration_hours, package_id)
    
    # Create transaction
    transaction = Transaction(
        user_id=user.id,
        package_id=package_id,
        transaction_type='purchase',
        amount=package.price,
        payment_method=request.form.get('payment_method', 'cash'),
        created_by=current_user.id,
        notes=request.form.get('notes')
    )
    db.session.add(transaction)
    
    # Update in MikroTik
    try:
        api = get_mikrotik_api()
        time_limit = api.format_time_limit(user.total_time_hours)
        api.update_hotspot_user(user.username, **{'limit-uptime': time_limit})
        user.last_sync = datetime.utcnow()
    except Exception as e:
        flash(f'Time added but MikroTik sync failed: {str(e)}', 'warning')
    
    db.session.commit()
    
    # Log the action
    log = SystemLog(
        admin_id=current_user.id,
        action='add_time',
        target_type='user',
        target_id=user.id,
        details=f'Added {package.duration_hours} hours to user: {user.username}'
    )
    db.session.add(log)
    db.session.commit()
    
    flash(f'Added {package.get_duration_display()} to user account', 'success')
    return redirect(url_for('users.view_user', user_id=user_id))

@bp.route('/<int:user_id>/toggle')
@login_required
def toggle_user(user_id):
    """Enable/disable user"""
    user = User.query.get_or_404(user_id)
    user.is_active = not user.is_active
    
    # Update in MikroTik
    try:
        api = get_mikrotik_api()
        if user.is_active:
            api.enable_user(user.username)
        else:
            api.disable_user(user.username)
        user.last_sync = datetime.utcnow()
    except Exception as e:
        flash(f'Status updated in database but MikroTik sync failed: {str(e)}', 'warning')
    
    db.session.commit()
    
    status = 'enabled' if user.is_active else 'disabled'
    flash(f'User {status} successfully', 'success')
    
    return redirect(url_for('users.view_user', user_id=user_id))

@bp.route('/<int:user_id>/disconnect')
@login_required
def disconnect_user(user_id):
    """Disconnect user from hotspot"""
    user = User.query.get_or_404(user_id)
    
    try:
        api = get_mikrotik_api()
        if api.disconnect_user(user.username):
            user.is_online = False
            db.session.commit()
            flash(f'User {user.username} disconnected successfully', 'success')
        else:
            flash(f'User {user.username} is not online', 'info')
    except Exception as e:
        flash(f'Failed to disconnect user: {str(e)}', 'danger')
    
    return redirect(url_for('users.view_user', user_id=user_id))

@bp.route('/<int:user_id>/delete', methods=['POST'])
@login_required
def delete_user(user_id):
    """Delete user"""
    user = User.query.get_or_404(user_id)
    username = user.username
    
    # Delete from MikroTik first
    try:
        api = get_mikrotik_api()
        api.delete_hotspot_user(username)
    except Exception as e:
        flash(f'Failed to delete from MikroTik: {str(e)}', 'warning')
    
    # Log the action before deleting
    log = SystemLog(
        admin_id=current_user.id,
        action='delete_user',
        target_type='user',
        target_id=user.id,
        details=f'Deleted user: {username}'
    )
    db.session.add(log)
    
    # Delete from database
    db.session.delete(user)
    db.session.commit()
    
    flash(f'User {username} deleted successfully', 'success')
    return redirect(url_for('users.list_users'))

@bp.route('/sync')
@login_required
def sync_users():
    """Sync all users with MikroTik"""
    try:
        api = get_mikrotik_api()
        mikrotik_users = api.get_hotspot_users()
        
        if not mikrotik_users:
            flash('No users found in MikroTik', 'info')
            return redirect(url_for('users.list_users'))
        
        synced = 0
        for mt_user in mikrotik_users:
            username = mt_user.get('name')
            if username:
                user = User.query.filter_by(username=username).first()
                if user:
                    user.mikrotik_id = mt_user.get('.id')
                    user.last_sync = datetime.utcnow()
                    synced += 1
        
        db.session.commit()
        flash(f'Synced {synced} users with MikroTik', 'success')
    
    except Exception as e:
        flash(f'Sync failed: {str(e)}', 'danger')
    
    return redirect(url_for('users.list_users'))