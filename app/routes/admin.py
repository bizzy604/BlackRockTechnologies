from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app
from flask_login import login_required, current_user
from sqlalchemy import func, desc
from datetime import datetime, timedelta
from app.models import db, User, Package, Session, Transaction, Voucher, SystemLog, Admin
from app.mikrotik_api import MikroTikAPI

bp = Blueprint('admin', __name__, url_prefix='/admin')

def get_mikrotik_api():
    """Get MikroTik API instance"""
    return MikroTikAPI(
        host=current_app.config['MIKROTIK_HOST'],
        username=current_app.config['MIKROTIK_USERNAME'],
        password=current_app.config['MIKROTIK_PASSWORD'],
        port=current_app.config['MIKROTIK_PORT'],
        use_ssl=current_app.config['MIKROTIK_USE_SSL']
    )

@bp.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard"""
    # Get statistics
    total_users = User.query.count()
    active_users = User.query.filter_by(is_active=True, is_online=True).count()
    total_packages = Package.query.filter_by(is_active=True).count()
    
    # Revenue statistics
    today = datetime.utcnow().date()
    today_revenue = db.session.query(func.sum(Transaction.amount)).filter(
        func.date(Transaction.created_at) == today,
        Transaction.transaction_type == 'purchase'
    ).scalar() or 0
    
    # This month's revenue
    first_day = datetime(today.year, today.month, 1)
    month_revenue = db.session.query(func.sum(Transaction.amount)).filter(
        Transaction.created_at >= first_day,
        Transaction.transaction_type == 'purchase'
    ).scalar() or 0
    
    # Get recent activities
    recent_users = User.query.order_by(desc(User.created_at)).limit(5).all()
    recent_sessions = Session.query.order_by(desc(Session.start_time)).limit(10).all()
    recent_transactions = Transaction.query.order_by(desc(Transaction.created_at)).limit(10).all()
    
    # Get online users from MikroTik
    try:
        api = get_mikrotik_api()
        online_sessions = api.get_active_sessions()
        mikrotik_connected = True
    except Exception as e:
        online_sessions = []
        mikrotik_connected = False
        flash(f'Could not connect to MikroTik: {str(e)}', 'warning')
    
    # Chart data - Revenue by day (last 7 days)
    revenue_data = []
    for i in range(6, -1, -1):
        date = today - timedelta(days=i)
        revenue = db.session.query(func.sum(Transaction.amount)).filter(
            func.date(Transaction.created_at) == date,
            Transaction.transaction_type == 'purchase'
        ).scalar() or 0
        revenue_data.append({
            'date': date.strftime('%d %b'),
            'revenue': float(revenue)
        })
    
    # User registrations by day (last 7 days)
    registration_data = []
    for i in range(6, -1, -1):
        date = today - timedelta(days=i)
        count = User.query.filter(
            func.date(User.created_at) == date
        ).count()
        registration_data.append({
            'date': date.strftime('%d %b'),
            'count': count
        })
    
    return render_template('admin/dashboard.html',
                         total_users=total_users,
                         active_users=active_users,
                         total_packages=total_packages,
                         today_revenue=today_revenue,
                         month_revenue=month_revenue,
                         recent_users=recent_users,
                         recent_sessions=recent_sessions,
                         recent_transactions=recent_transactions,
                         online_sessions=online_sessions,
                         mikrotik_connected=mikrotik_connected,
                         revenue_data=revenue_data,
                         registration_data=registration_data)

@bp.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    """System settings"""
    if request.method == 'POST':
        # Update MikroTik settings
        current_app.config['MIKROTIK_HOST'] = request.form.get('mikrotik_host')
        current_app.config['MIKROTIK_USERNAME'] = request.form.get('mikrotik_username')
        current_app.config['MIKROTIK_PASSWORD'] = request.form.get('mikrotik_password')
        current_app.config['MIKROTIK_PORT'] = int(request.form.get('mikrotik_port', 443))
        
        flash('Settings updated successfully', 'success')
        return redirect(url_for('admin.settings'))
    
    # Test MikroTik connection
    mikrotik_status = 'Unknown'
    try:
        api = get_mikrotik_api()
        if api.test_connection():
            mikrotik_status = 'Connected'
            identity = api.get_system_identity()
            mikrotik_name = identity.get('name', 'Unknown') if identity else 'Unknown'
        else:
            mikrotik_status = 'Failed'
            mikrotik_name = 'N/A'
    except Exception as e:
        mikrotik_status = f'Error: {str(e)}'
        mikrotik_name = 'N/A'
    
    return render_template('admin/settings.html',
                         mikrotik_status=mikrotik_status,
                         mikrotik_name=mikrotik_name)

@bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    """Admin profile management"""
    if request.method == 'POST':
        current_user.full_name = request.form.get('full_name')
        current_user.email = request.form.get('email')
        
        # Change password if provided
        current_password = request.form.get('current_password')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')
        
        if new_password:
            if not current_user.check_password(current_password):
                flash('Current password is incorrect', 'danger')
                return redirect(url_for('admin.profile'))
            
            if new_password != confirm_password:
                flash('New passwords do not match', 'danger')
                return redirect(url_for('admin.profile'))
            
            current_user.set_password(new_password)
            flash('Password changed successfully', 'success')
        
        db.session.commit()
        flash('Profile updated successfully', 'success')
        return redirect(url_for('admin.profile'))
    
    return render_template('admin/profile.html')

@bp.route('/admins')
@login_required
def admins():
    """Manage admin users"""
    if current_user.role != 'superadmin':
        flash('Access denied. Superadmin only.', 'danger')
        return redirect(url_for('admin.dashboard'))
    
    admins = Admin.query.all()
    return render_template('admin/admins.html', admins=admins)

@bp.route('/admins/add', methods=['GET', 'POST'])
@login_required
def add_admin():
    """Add new admin"""
    if current_user.role != 'superadmin':
        flash('Access denied. Superadmin only.', 'danger')
        return redirect(url_for('admin.dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        full_name = request.form.get('full_name')
        role = request.form.get('role', 'admin')
        
        # Check if username exists
        if Admin.query.filter_by(username=username).first():
            flash('Username already exists', 'danger')
            return redirect(url_for('admin.add_admin'))
        
        admin = Admin(
            username=username,
            email=email,
            full_name=full_name,
            role=role
        )
        admin.set_password(password)
        
        db.session.add(admin)
        db.session.commit()
        
        # Log the action
        log = SystemLog(
            admin_id=current_user.id,
            action='create_admin',
            target_type='admin',
            target_id=admin.id,
            details=f'Created new admin: {username}'
        )
        db.session.add(log)
        db.session.commit()
        
        flash(f'Admin {username} created successfully', 'success')
        return redirect(url_for('admin.admins'))
    
    return render_template('admin/add_admin.html')

@bp.route('/admins/<int:admin_id>/toggle')
@login_required
def toggle_admin(admin_id):
    """Enable/disable admin"""
    if current_user.role != 'superadmin':
        flash('Access denied. Superadmin only.', 'danger')
        return redirect(url_for('admin.dashboard'))
    
    admin = Admin.query.get_or_404(admin_id)
    
    if admin.id == current_user.id:
        flash('You cannot deactivate yourself', 'danger')
        return redirect(url_for('admin.admins'))
    
    admin.is_active = not admin.is_active
    db.session.commit()
    
    status = 'activated' if admin.is_active else 'deactivated'
    flash(f'Admin {admin.username} {status} successfully', 'success')
    
    return redirect(url_for('admin.admins'))

@bp.route('/logs')
@login_required
def logs():
    """View system logs"""
    page = request.args.get('page', 1, type=int)
    per_page = 50
    
    logs = SystemLog.query.order_by(desc(SystemLog.created_at)).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return render_template('admin/logs.html', logs=logs)