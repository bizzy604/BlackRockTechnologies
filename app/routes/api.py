from flask import Blueprint, jsonify, request, current_app
from flask_login import login_required
from sqlalchemy import func
from datetime import datetime, timedelta
from app.models import db, User, Package, Session, Transaction, Voucher
from app.mikrotik_api import MikroTikAPI
import secrets

bp = Blueprint('api', __name__, url_prefix='/api')

def get_mikrotik_api():
    """Get MikroTik API instance"""
    return MikroTikAPI(
        host=current_app.config['MIKROTIK_HOST'],
        username=current_app.config['MIKROTIK_USERNAME'],
        password=current_app.config['MIKROTIK_PASSWORD'],
        port=current_app.config['MIKROTIK_PORT'],
        use_ssl=current_app.config['MIKROTIK_USE_SSL']
    )

@bp.route('/users', methods=['GET'])
@login_required
def get_users():
    """Get all users"""
    users = User.query.all()
    return jsonify([{
        'id': u.id,
        'username': u.username,
        'full_name': u.full_name,
        'email': u.email,
        'is_active': u.is_active,
        'is_online': u.is_online,
        'expires_at': u.expires_at.isoformat() if u.expires_at else None,
        'remaining_hours': u.get_remaining_time_hours()
    } for u in users])

@bp.route('/users/<int:user_id>', methods=['GET'])
@login_required
def get_user(user_id):
    """Get user details"""
    user = User.query.get_or_404(user_id)
    return jsonify({
        'id': user.id,
        'username': user.username,
        'full_name': user.full_name,
        'email': user.email,
        'phone': user.phone,
        'package_id': user.package_id,
        'is_active': user.is_active,
        'is_online': user.is_online,
        'total_time_hours': user.total_time_hours,
        'used_time_minutes': user.used_time_minutes,
        'remaining_hours': user.get_remaining_time_hours(),
        'expires_at': user.expires_at.isoformat() if user.expires_at else None,
        'created_at': user.created_at.isoformat()
    })

@bp.route('/packages', methods=['GET'])
@login_required
def get_packages():
    """Get all active packages"""
    packages = Package.query.filter_by(is_active=True).all()
    return jsonify([{
        'id': p.id,
        'name': p.name,
        'description': p.description,
        'duration_hours': p.duration_hours,
        'price': p.price,
        'bandwidth_limit': p.bandwidth_limit
    } for p in packages])

@bp.route('/sessions/active', methods=['GET'])
@login_required
def get_active_sessions():
    """Get active sessions from MikroTik"""
    try:
        api = get_mikrotik_api()
        sessions = api.get_active_sessions()
        return jsonify(sessions)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@bp.route('/vouchers/generate', methods=['POST'])
@login_required
def generate_vouchers():
    """Generate vouchers"""
    data = request.get_json()
    
    package_id = data.get('package_id')
    quantity = data.get('quantity', 1)
    expires_days = data.get('expires_days', 30)
    
    if not package_id:
        return jsonify({'error': 'package_id is required'}), 400
    
    package = Package.query.get_or_404(package_id)
    
    # Generate vouchers
    vouchers = []
    batch_id = secrets.token_hex(8)
    expires_at = datetime.utcnow() + timedelta(days=expires_days)
    
    for _ in range(quantity):
        code = Voucher.generate_code()
        voucher = Voucher(
            code=code,
            package_id=package_id,
            batch_id=batch_id,
            expires_at=expires_at
        )
        db.session.add(voucher)
        vouchers.append({
            'code': code,
            'package': package.name,
            'expires_at': expires_at.isoformat()
        })
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'batch_id': batch_id,
        'vouchers': vouchers
    })

@bp.route('/vouchers/redeem', methods=['POST'])
def redeem_voucher():
    """Redeem a voucher (public endpoint)"""
    data = request.get_json()
    
    code = data.get('code')
    username = data.get('username')
    
    if not code or not username:
        return jsonify({'error': 'code and username are required'}), 400
    
    # Find voucher
    voucher = Voucher.query.filter_by(code=code.upper()).first()
    
    if not voucher:
        return jsonify({'error': 'Invalid voucher code'}), 404
    
    if voucher.is_used:
        return jsonify({'error': 'Voucher already used'}), 400
    
    if voucher.expires_at and voucher.expires_at < datetime.utcnow():
        return jsonify({'error': 'Voucher has expired'}), 400
    
    # Check if user exists
    user = User.query.filter_by(username=username).first()
    
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    # Apply voucher
    package = voucher.package
    user.add_time(package.duration_hours, package.id)
    
    voucher.is_used = True
    voucher.used_by = user.id
    voucher.used_at = datetime.utcnow()
    
    # Create transaction
    transaction = Transaction(
        user_id=user.id,
        package_id=package.id,
        transaction_type='purchase',
        amount=package.price,
        payment_method='voucher',
        reference=code
    )
    db.session.add(transaction)
    
    # Update MikroTik
    try:
        api = get_mikrotik_api()
        time_limit = api.format_time_limit(user.total_time_hours)
        api.update_hotspot_user(username, **{'limit-uptime': time_limit})
    except Exception as e:
        pass
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': f'Voucher redeemed successfully. {package.get_duration_display()} added to your account.',
        'package': package.name,
        'expires_at': user.expires_at.isoformat()
    })

@bp.route('/stats', methods=['GET'])
@login_required
def get_stats():
    """Get system statistics"""
    today = datetime.utcnow().date()
    
    stats = {
        'total_users': User.query.count(),
        'active_users': User.query.filter_by(is_active=True).count(),
        'online_users': User.query.filter_by(is_online=True).count(),
        'total_packages': Package.query.filter_by(is_active=True).count(),
        'today_revenue': db.session.query(func.sum(Transaction.amount)).filter(
            func.date(Transaction.created_at) == today,
            Transaction.transaction_type == 'purchase'
        ).scalar() or 0,
        'total_sessions': Session.query.count(),
        'active_sessions': Session.query.filter_by(is_active=True).count()
    }
    
    return jsonify(stats)

@bp.route('/mpesa/callback', methods=['POST'])
def mpesa_callback():
    """M-Pesa STK Push Callback"""
    try:
        data = request.get_json()
        current_app.logger.info(f"M-Pesa Callback: {data}")
        
        # Parse callback data
        stk_callback = data.get('Body', {}).get('stkCallback', {})
        result_code = stk_callback.get('ResultCode')
        checkout_request_id = stk_callback.get('CheckoutRequestID')
        callback_metadata = stk_callback.get('CallbackMetadata', {}).get('Item', [])
        
        # Find transaction
        transaction = Transaction.query.filter_by(mpesa_request_id=checkout_request_id).first()
        
        if not transaction:
            current_app.logger.error(f"Transaction not found for CheckoutRequestID: {checkout_request_id}")
            return jsonify({'ResultCode': 1, 'ResultDesc': 'Transaction not found'}), 404
            
        if result_code == 0:
            # Payment Successful
            amount_paid = 0
            mpesa_receipt = None
            
            for item in callback_metadata:
                name = item.get('Name')
                value = item.get('Value')
                if name == 'Amount':
                    amount_paid = value
                elif name == 'MpesaReceiptNumber':
                    mpesa_receipt = value
            
            # Update transaction
            transaction.status = 'completed'
            transaction.reference = mpesa_receipt
            # transaction.amount = amount_paid # Could verify amount matches
            
            # Add time to user
            user = User.query.get(transaction.user_id)
            package = Package.query.get(transaction.package_id)
            
            if user and package:
                user.add_time(package.duration_hours, package.id)
                
                # Update MikroTik
                try:
                    from app.mikrotik_api import MikroTikAPI
                    api = get_mikrotik_api()
                    time_limit = api.format_time_limit(user.total_time_hours)
                    
                    # Check if user exists in MikroTik
                    mt_user = api.get_hotspot_users(user.username)
                    if mt_user:
                        api.enable_user(user.username)
                        api.update_hotspot_user(user.username, **{'limit-uptime': time_limit})
                    else:
                        # Create user if doesn't exist
                        api.add_hotspot_user(
                            user.username, 
                            user.password, 
                            profile='default', 
                            limit_uptime=time_limit,
                            comment='Created via M-Pesa Callback'
                        )
                    
                    user.last_sync = datetime.utcnow()
                except Exception as e:
                    current_app.logger.error(f"MikroTik Sync Error (M-Pesa): {str(e)}")
                    
            db.session.commit()
            current_app.logger.info(f"Payment successful: {mpesa_receipt} for {amount_paid}")
            
        else:
            # Payment Failed/Cancelled
            transaction.status = 'failed'
            transaction.reference = stk_callback.get('ResultDesc') # Reason for failure
            db.session.commit()
            current_app.logger.warning(f"Payment failed: {stk_callback.get('ResultDesc')}")
            
        return jsonify({'ResultCode': 0, 'ResultDesc': 'Callback received successfully'})
        
    except Exception as e:
        current_app.logger.error(f"Callback Processing Error: {str(e)}")
        return jsonify({'ResultCode': 1, 'ResultDesc': 'Internal Error'}), 500