from flask import Blueprint, render_template, request, jsonify, current_app
from flask_login import login_required
from sqlalchemy import func, desc, extract
from datetime import datetime, timedelta
from app.models import db, User, Package, Session, Transaction, Voucher
import json

bp = Blueprint('reports', __name__, url_prefix='/reports')

@bp.route('/')
@login_required
def index():
    """Reports dashboard"""
    return render_template('admin/reports/index.html')

@bp.route('/revenue')
@login_required
def revenue_report():
    """Revenue report"""
    # Get date range from request
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    # Default to last 30 days
    if not end_date_str:
        end_date = datetime.utcnow()
    else:
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
    
    if not start_date_str:
        start_date = end_date - timedelta(days=30)
    else:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
    
    # Get revenue data
    transactions = Transaction.query.filter(
        Transaction.created_at >= start_date,
        Transaction.created_at <= end_date,
        Transaction.transaction_type == 'purchase'
    ).all()
    
    total_revenue = sum(t.amount for t in transactions)
    transaction_count = len(transactions)
    
    # Revenue by payment method
    revenue_by_method = db.session.query(
        Transaction.payment_method,
        func.sum(Transaction.amount).label('total'),
        func.count(Transaction.id).label('count')
    ).filter(
        Transaction.created_at >= start_date,
        Transaction.created_at <= end_date,
        Transaction.transaction_type == 'purchase'
    ).group_by(Transaction.payment_method).all()
    
    # Revenue by package
    revenue_by_package = db.session.query(
        Package.name,
        func.sum(Transaction.amount).label('total'),
        func.count(Transaction.id).label('count')
    ).join(Transaction).filter(
        Transaction.created_at >= start_date,
        Transaction.created_at <= end_date,
        Transaction.transaction_type == 'purchase'
    ).group_by(Package.id).all()
    
    # Daily revenue
    daily_revenue = db.session.query(
        func.date(Transaction.created_at).label('date'),
        func.sum(Transaction.amount).label('revenue')
    ).filter(
        Transaction.created_at >= start_date,
        Transaction.created_at <= end_date,
        Transaction.transaction_type == 'purchase'
    ).group_by(func.date(Transaction.created_at)).all()
    
    # Format for chart
    chart_data = {
        'dates': [str(r.date) for r in daily_revenue],
        'revenue': [float(r.revenue) for r in daily_revenue]
    }
    
    return render_template('admin/reports/revenue.html',
                         start_date=start_date,
                         end_date=end_date,
                         total_revenue=total_revenue,
                         transaction_count=transaction_count,
                         revenue_by_method=revenue_by_method,
                         revenue_by_package=revenue_by_package,
                         chart_data=json.dumps(chart_data))

@bp.route('/users')
@login_required
def users_report():
    """Users report"""
    # User statistics
    total_users = User.query.count()
    active_users = User.query.filter_by(is_active=True).count()
    online_users = User.query.filter_by(is_online=True).count()
    expired_users = User.query.filter(User.expires_at < datetime.utcnow()).count()
    
    # New users by day (last 30 days)
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    new_users_daily = db.session.query(
        func.date(User.created_at).label('date'),
        func.count(User.id).label('count')
    ).filter(
        User.created_at >= thirty_days_ago
    ).group_by(func.date(User.created_at)).all()
    
    # Users by package
    users_by_package = db.session.query(
        Package.name,
        func.count(User.id).label('count')
    ).join(User).group_by(Package.id).all()
    
    # Top users by sessions
    top_users = db.session.query(
        User,
        func.count(Session.id).label('session_count'),
        func.sum(Session.duration_minutes).label('total_minutes')
    ).join(Session).group_by(User.id).order_by(
        desc('session_count')
    ).limit(10).all()
    
    # Chart data
    chart_data = {
        'dates': [str(r.date) for r in new_users_daily],
        'users': [r.count for r in new_users_daily]
    }
    
    return render_template('admin/reports/users.html',
                         total_users=total_users,
                         active_users=active_users,
                         online_users=online_users,
                         expired_users=expired_users,
                         users_by_package=users_by_package,
                         top_users=top_users,
                         chart_data=json.dumps(chart_data))

@bp.route('/sessions')
@login_required
def sessions_report():
    """Sessions report"""
    # Get date range
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    if not end_date_str:
        end_date = datetime.utcnow()
    else:
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
    
    if not start_date_str:
        start_date = end_date - timedelta(days=30)
    else:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
    
    # Session statistics
    total_sessions = Session.query.filter(
        Session.start_time >= start_date,
        Session.start_time <= end_date
    ).count()
    
    active_sessions = Session.query.filter_by(is_active=True).count()
    
    total_duration = db.session.query(
        func.sum(Session.duration_minutes)
    ).filter(
        Session.start_time >= start_date,
        Session.start_time <= end_date
    ).scalar() or 0
    
    avg_duration = total_duration / total_sessions if total_sessions > 0 else 0
    
    # Total data usage
    total_data = db.session.query(
        func.sum(Session.bytes_in + Session.bytes_out)
    ).filter(
        Session.start_time >= start_date,
        Session.start_time <= end_date
    ).scalar() or 0
    
    # Sessions by day
    sessions_by_day = db.session.query(
        func.date(Session.start_time).label('date'),
        func.count(Session.id).label('count')
    ).filter(
        Session.start_time >= start_date,
        Session.start_time <= end_date
    ).group_by(func.date(Session.start_time)).all()
    
    # Peak hours
    peak_hours = db.session.query(
        extract('hour', Session.start_time).label('hour'),
        func.count(Session.id).label('count')
    ).filter(
        Session.start_time >= start_date,
        Session.start_time <= end_date
    ).group_by('hour').order_by(desc('count')).all()
    
    # Chart data
    chart_data = {
        'dates': [str(r.date) for r in sessions_by_day],
        'sessions': [r.count for r in sessions_by_day],
        'hours': [int(r.hour) for r in peak_hours],
        'counts': [r.count for r in peak_hours]
    }
    
    return render_template('admin/reports/sessions.html',
                         start_date=start_date,
                         end_date=end_date,
                         total_sessions=total_sessions,
                         active_sessions=active_sessions,
                         avg_duration=avg_duration,
                         total_data=total_data,
                         peak_hours=peak_hours,
                         chart_data=json.dumps(chart_data))

@bp.route('/vouchers')
@login_required
def vouchers_report():
    """Vouchers report"""
    # Voucher statistics
    total_vouchers = Voucher.query.count()
    used_vouchers = Voucher.query.filter_by(is_used=True).count()
    unused_vouchers = Voucher.query.filter_by(is_used=False).count()
    expired_vouchers = Voucher.query.filter(
        Voucher.expires_at < datetime.utcnow(),
        Voucher.is_used == False
    ).count()
    
    # Vouchers by package
    vouchers_by_package = db.session.query(
        Package.name,
        func.count(Voucher.id).label('total'),
        func.sum(func.cast(Voucher.is_used, db.Integer)).label('used')
    ).join(Voucher).group_by(Package.id).all()
    
    # Recent voucher usage
    recent_usage = Voucher.query.filter_by(is_used=True).order_by(
        desc(Voucher.used_at)
    ).limit(20).all()
    
    return render_template('admin/reports/vouchers.html',
                         total_vouchers=total_vouchers,
                         used_vouchers=used_vouchers,
                         unused_vouchers=unused_vouchers,
                         expired_vouchers=expired_vouchers,
                         vouchers_by_package=vouchers_by_package,
                         recent_usage=recent_usage)

@bp.route('/export/revenue')
@login_required
def export_revenue():
    """Export revenue report to CSV"""
    import io
    import csv
    from flask import make_response
    
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    if not end_date_str:
        end_date = datetime.utcnow()
    else:
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
    
    if not start_date_str:
        start_date = end_date - timedelta(days=30)
    else:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
    
    transactions = Transaction.query.filter(
        Transaction.created_at >= start_date,
        Transaction.created_at <= end_date
    ).all()
    
    # Create CSV
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow(['Date', 'User', 'Package', 'Amount', 'Payment Method', 'Reference'])
    
    # Write data
    for t in transactions:
        writer.writerow([
            t.created_at.strftime('%Y-%m-%d %H:%M'),
            t.user.username if t.user else 'N/A',
            t.package.name if t.package else 'N/A',
            t.amount,
            t.payment_method,
            t.reference or ''
        ])
    
    # Create response
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = f'attachment; filename=revenue_report_{start_date.strftime("%Y%m%d")}_to_{end_date.strftime("%Y%m%d")}.csv'
    
    return response