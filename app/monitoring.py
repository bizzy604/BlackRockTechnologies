from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime, timedelta
from app.models import db, User, Session
from app.mikrotik_api import MikroTikAPI
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class MonitoringService:
    """Background service to monitor and manage user sessions"""
    
    def __init__(self, app):
        self.app = app
        self.scheduler = BackgroundScheduler()
        
    def start(self):
        """Start the monitoring service"""
        # Schedule session monitoring every minute
        self.scheduler.add_job(
            func=self.monitor_sessions,
            trigger="interval",
            seconds=self.app.config['MONITOR_INTERVAL'],
            id='monitor_sessions',
            name='Monitor active sessions',
            replace_existing=True
        )
        
        # Schedule expired users check every 5 minutes
        self.scheduler.add_job(
            func=self.check_expired_users,
            trigger="interval",
            minutes=5,
            id='check_expired_users',
            name='Check and disable expired users',
            replace_existing=True
        )
        
        self.scheduler.start()
        logger.info("Monitoring service started")
    
    def stop(self):
        """Stop the monitoring service"""
        self.scheduler.shutdown()
        logger.info("Monitoring service stopped")
    
    def monitor_sessions(self):
        """Monitor active sessions and update database"""
        with self.app.app_context():
            try:
                api = MikroTikAPI(
                    host=self.app.config['MIKROTIK_HOST'],
                    username=self.app.config['MIKROTIK_USERNAME'],
                    password=self.app.config['MIKROTIK_PASSWORD'],
                    port=self.app.config['MIKROTIK_PORT'],
                    use_ssl=self.app.config['MIKROTIK_USE_SSL']
                )
                
                # Get active sessions from MikroTik
                mikrotik_sessions = api.get_active_sessions()
                
                if not mikrotik_sessions:
                    # No active sessions, mark all users as offline
                    User.query.update({User.is_online: False})
                    Session.query.filter_by(is_active=True).update({
                        'is_active': False,
                        'end_time': datetime.utcnow()
                    })
                    db.session.commit()
                    return
                
                # Get usernames from MikroTik sessions
                active_usernames = {s.get('user') for s in mikrotik_sessions}
                
                # Update user statuses
                User.query.update({User.is_online: False})
                
                for mt_session in mikrotik_sessions:
                    username = mt_session.get('user')
                    user = User.query.filter_by(username=username).first()
                    
                    if not user:
                        continue
                    
                    # Update user status
                    user.is_online = True
                    user.mac_address = mt_session.get('mac-address')
                    user.ip_address = mt_session.get('address')
                    user.last_login = datetime.utcnow()
                    
                    # Get or create active session
                    session = Session.query.filter_by(
                        user_id=user.id,
                        is_active=True
                    ).first()
                    
                    if not session:
                        # Create new session
                        session = Session(
                            user_id=user.id,
                            mikrotik_session_id=mt_session.get('.id'),
                            mac_address=mt_session.get('mac-address'),
                            ip_address=mt_session.get('address'),
                            start_time=datetime.utcnow(),
                            is_active=True
                        )
                        db.session.add(session)
                    else:
                        # Update existing session
                        uptime_str = mt_session.get('uptime', '0m')
                        duration_minutes = api.format_uptime(uptime_str)
                        
                        session.duration_minutes = duration_minutes
                        session.bytes_in = int(mt_session.get('bytes-in', 0))
                        session.bytes_out = int(mt_session.get('bytes-out', 0))
                        
                        # Update user's used time
                        user.used_time_minutes = user.used_time_minutes + 1
                        
                        # Check if user has exceeded time limit
                        if user.is_expired() or user.get_remaining_time_hours() <= 0:
                            user.is_active = False
                            try:
                                api.disconnect_user(username)
                                logger.info(f"Disconnected expired user: {username}")
                            except Exception as e:
                                logger.error(f"Failed to disconnect user {username}: {e}")
                
                # Close sessions for users no longer active in MikroTik
                all_users = User.query.all()
                for user in all_users:
                    if user.username not in active_usernames:
                        active_sessions = Session.query.filter_by(
                            user_id=user.id,
                            is_active=True
                        ).all()
                        
                        for session in active_sessions:
                            session.is_active = False
                            session.end_time = datetime.utcnow()
                            if session.start_time:
                                duration = (session.end_time - session.start_time).total_seconds() / 60
                                session.duration_minutes = int(duration)
                
                db.session.commit()
                logger.info(f"Monitored {len(mikrotik_sessions)} active sessions")
                
            except Exception as e:
                logger.error(f"Session monitoring error: {e}")
                db.session.rollback()
    
    def check_expired_users(self):
        """Check for expired users and disable them"""
        with self.app.app_context():
            try:
                api = MikroTikAPI(
                    host=self.app.config['MIKROTIK_HOST'],
                    username=self.app.config['MIKROTIK_USERNAME'],
                    password=self.app.config['MIKROTIK_PASSWORD'],
                    port=self.app.config['MIKROTIK_PORT'],
                    use_ssl=self.app.config['MIKROTIK_USE_SSL']
                )
                
                # Find expired users
                expired_users = User.query.filter(
                    User.expires_at < datetime.utcnow(),
                    User.is_active == True
                ).all()
                
                for user in expired_users:
                    user.is_active = False
                    
                    # Disconnect from MikroTik
                    try:
                        api.disconnect_user(user.username)
                        api.disable_user(user.username)
                        logger.info(f"Disabled expired user: {user.username}")
                    except Exception as e:
                        logger.error(f"Failed to disable user {user.username}: {e}")
                
                if expired_users:
                    db.session.commit()
                    logger.info(f"Disabled {len(expired_users)} expired users")
                
            except Exception as e:
                logger.error(f"Expired user check error: {e}")
                db.session.rollback()