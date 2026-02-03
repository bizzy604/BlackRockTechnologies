from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app
from flask_login import login_required, current_user
from sqlalchemy import desc
from app.models import db, Package, SystemLog
from app.mikrotik_api import MikroTikAPI

bp = Blueprint('packages', __name__, url_prefix='/packages')

def get_mikrotik_api():
    """Get MikroTik API instance"""
    return MikroTikAPI(
        host=current_app.config['MIKROTIK_HOST'],
        username=current_app.config['MIKROTIK_USERNAME'],
        password=current_app.config['MIKROTIK_PASSWORD'],
        port=current_app.config['MIKROTIK_PORT'],
        use_ssl=current_app.config['MIKROTIK_USE_SSL']
    )

@bp.route('/')
@login_required
def list_packages():
    """List all packages"""
    packages = Package.query.order_by(Package.duration_hours).all()
    return render_template('admin/packages/list.html', packages=packages)

@bp.route('/add', methods=['GET', 'POST'])
@login_required
def add_package():
    """Add new package"""
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        duration_hours = request.form.get('duration_hours', type=int)
        price = request.form.get('price', type=float)
        bandwidth_limit = request.form.get('bandwidth_limit')
        
        # Validate
        if not name or not duration_hours or not price:
            flash('Please fill in all required fields', 'danger')
            return redirect(url_for('packages.add_package'))
        
        # Create package
        package = Package(
            name=name,
            description=description,
            duration_hours=duration_hours,
            price=price,
            bandwidth_limit=bandwidth_limit,
            is_active=True
        )
        
        db.session.add(package)
        db.session.flush()
        
        # Create MikroTik profile if bandwidth is specified
        if bandwidth_limit:
            try:
                api = get_mikrotik_api()
                profile_name = f"Package_{package.id}"
                api.create_user_profile(
                    name=profile_name,
                    rate_limit=bandwidth_limit,
                    shared_users=1
                )
                flash(f'Package created with MikroTik profile: {profile_name}', 'success')
            except Exception as e:
                flash(f'Package created but MikroTik profile creation failed: {str(e)}', 'warning')
        
        # Log the action
        log = SystemLog(
            admin_id=current_user.id,
            action='create_package',
            target_type='package',
            target_id=package.id,
            details=f'Created package: {name}'
        )
        db.session.add(log)
        db.session.commit()
        
        flash(f'Package "{name}" created successfully', 'success')
        return redirect(url_for('packages.list_packages'))
    
    return render_template('admin/packages/add.html')

@bp.route('/<int:package_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_package(package_id):
    """Edit package"""
    package = Package.query.get_or_404(package_id)
    
    if request.method == 'POST':
        package.name = request.form.get('name')
        package.description = request.form.get('description')
        package.duration_hours = request.form.get('duration_hours', type=int)
        package.price = request.form.get('price', type=float)
        package.bandwidth_limit = request.form.get('bandwidth_limit')
        
        db.session.commit()
        
        # Log the action
        log = SystemLog(
            admin_id=current_user.id,
            action='update_package',
            target_type='package',
            target_id=package.id,
            details=f'Updated package: {package.name}'
        )
        db.session.add(log)
        db.session.commit()
        
        flash('Package updated successfully', 'success')
        return redirect(url_for('packages.list_packages'))
    
    return render_template('admin/packages/edit.html', package=package)

@bp.route('/<int:package_id>/toggle')
@login_required
def toggle_package(package_id):
    """Enable/disable package"""
    package = Package.query.get_or_404(package_id)
    package.is_active = not package.is_active
    
    db.session.commit()
    
    status = 'activated' if package.is_active else 'deactivated'
    flash(f'Package {status} successfully', 'success')
    
    return redirect(url_for('packages.list_packages'))

@bp.route('/<int:package_id>/delete', methods=['POST'])
@login_required
def delete_package(package_id):
    """Delete package"""
    package = Package.query.get_or_404(package_id)
    
    # Check if package has users
    if package.users.count() > 0:
        flash('Cannot delete package with active users', 'danger')
        return redirect(url_for('packages.list_packages'))
    
    name = package.name
    
    # Try to delete MikroTik profile
    try:
        api = get_mikrotik_api()
        profile_name = f"Package_{package.id}"
        api.delete_user_profile(profile_name)
    except Exception as e:
        pass  # Profile might not exist
    
    # Log the action
    log = SystemLog(
        admin_id=current_user.id,
        action='delete_package',
        target_type='package',
        target_id=package.id,
        details=f'Deleted package: {name}'
    )
    db.session.add(log)
    
    db.session.delete(package)
    db.session.commit()
    
    flash(f'Package "{name}" deleted successfully', 'success')
    return redirect(url_for('packages.list_packages'))

@bp.route('/initialize')
@login_required
def initialize_packages():
    """Initialize default packages"""
    if Package.query.count() > 0:
        flash('Packages already initialized', 'info')
        return redirect(url_for('packages.list_packages'))
    
    # Create default packages from config
    for pkg_data in current_app.config['DEFAULT_PACKAGES']:
        package = Package(**pkg_data)
        db.session.add(package)
    
    db.session.commit()
    
    flash('Default packages initialized successfully', 'success')
    return redirect(url_for('packages.list_packages'))