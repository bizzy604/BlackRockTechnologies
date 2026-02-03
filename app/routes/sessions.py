from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app
from flask_login import login_required
from sqlalchemy import desc
from datetime import datetime
from app.models import db, Session, User
from app.mikrotik_api import MikroTikAPI

bp = Blueprint('sessions', __name__, url_prefix='/sessions')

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
def list_sessions():
    """List all sessions"""
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all')
    
    query = Session.query
    
    # Apply status filter
    if status == 'active':
        query = query.filter_by(is_active=True)
    elif status == 'completed':
        query = query.filter_by(is_active=False)
    
    sessions = query.order_by(desc(Session.start_time)).paginate(
        page=page, per_page=current_app.config['SESSIONS_PER_PAGE'], error_out=False
    )
    
    return render_template('admin/sessions/list.html', sessions=sessions, status=status)

@bp.route('/active')
@login_required
def active_sessions():
    """View active sessions from MikroTik"""
    try:
        api = get_mikrotik_api()
        mikrotik_sessions = api.get_active_sessions()
        
        # Match with database users
        sessions_data = []
        for mt_session in mikrotik_sessions:
            username = mt_session.get('user')
            user = User.query.filter_by(username=username).first()
            
            sessions_data.append({
                'mikrotik_id': mt_session.get('.id'),
                'username': username,
                'user': user,
                'mac_address': mt_session.get('mac-address'),
                'ip_address': mt_session.get('address'),
                'uptime': mt_session.get('uptime'),
                'bytes_in': int(mt_session.get('bytes-in', 0)),
                'bytes_out': int(mt_session.get('bytes-out', 0)),
                'login_time': mt_session.get('login-by')
            })
        
        return render_template('admin/sessions/active.html', sessions=sessions_data)
    
    except Exception as e:
        flash(f'Failed to fetch active sessions: {str(e)}', 'danger')
        return redirect(url_for('admin.dashboard'))

@bp.route('/<int:session_id>')
@login_required
def view_session(session_id):
    """View session details"""
    session = Session.query.get_or_404(session_id)
    return render_template('admin/sessions/view.html', session=session)

@bp.route('/disconnect/<username>')
@login_required
def disconnect_session(username):
    """Disconnect active session"""
    try:
        api = get_mikrotik_api()
        if api.disconnect_user(username):
            # Update user status
            user = User.query.filter_by(username=username).first()
            if user:
                user.is_online = False
                db.session.commit()
            
            flash(f'User {username} disconnected successfully', 'success')
        else:
            flash(f'User {username} is not online', 'info')
    except Exception as e:
        flash(f'Failed to disconnect user: {str(e)}', 'danger')
    
    return redirect(url_for('sessions.active_sessions'))

@bp.route('/sync')
@login_required
def sync_sessions():
    """Sync active sessions with database"""
    try:
        api = get_mikrotik_api()
        mikrotik_sessions = api.get_active_sessions()
        
        # Update user online status
        User.query.update({User.is_online: False})
        
        synced = 0
        for mt_session in mikrotik_sessions:
            username = mt_session.get('user')
            user = User.query.filter_by(username=username).first()
            
            if user:
                user.is_online = True
                user.mac_address = mt_session.get('mac-address')
                user.ip_address = mt_session.get('address')
                
                # Check if there's an active session in database
                active_session = Session.query.filter_by(
                    user_id=user.id,
                    is_active=True
                ).first()
                
                if not active_session:
                    # Create new session record
                    session = Session(
                        user_id=user.id,
                        mikrotik_session_id=mt_session.get('.id'),
                        mac_address=mt_session.get('mac-address'),
                        ip_address=mt_session.get('address'),
                        start_time=datetime.utcnow(),
                        is_active=True
                    )
                    db.session.add(session)
                
                synced += 1
        
        db.session.commit()
        flash(f'Synced {synced} active sessions', 'success')
    
    except Exception as e:
        flash(f'Sync failed: {str(e)}', 'danger')
    
    return redirect(url_for('sessions.active_sessions'))