from flask import Flask, render_template, redirect, url_for
from flask_login import LoginManager
from flask_migrate import Migrate
import os

from app.models import db, Admin, User
from config.config import config

login_manager = LoginManager()
migrate = Migrate()

def create_app(config_name=None):
    """Application factory"""
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'development')
    
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    
    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    
    # Configure login manager
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'info'
    
    # Configure logging
    import logging
    from logging.handlers import RotatingFileHandler
    
    if not os.path.exists('logs'):
        os.mkdir('logs')
        
    file_handler = RotatingFileHandler('logs/app.log', maxBytes=10240, backupCount=10)
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
    ))
    file_handler.setLevel(logging.INFO)
    app.logger.addHandler(file_handler)
    app.logger.setLevel(logging.INFO)
    app.logger.info("BLACKROCK TECHNOLOGIES startup")
    
    @login_manager.user_loader
    def load_user(user_id):
        if not user_id:
            return None
            
        try:
            if user_id.startswith('admin-'):
                return Admin.query.get(int(user_id.split('-')[1]))
            elif user_id.startswith('user-'):
                return User.query.get(int(user_id.split('-')[1]))
            else:
                # Legacy support or fallback
                return Admin.query.get(int(user_id))
        except (ValueError, IndexError):
            return None
    
    # Register blueprints
    from app.routes import auth, admin, users, packages, sessions, reports, api, portal
    
    app.register_blueprint(auth.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(users.bp)
    app.register_blueprint(packages.bp)
    app.register_blueprint(sessions.bp)
    app.register_blueprint(reports.bp)
    app.register_blueprint(api.bp)
    app.register_blueprint(portal.bp)
    
    # Root route
    @app.route('/')
    def index():
        return redirect(url_for('admin.dashboard'))
    
    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return render_template('errors/404.html'), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template('errors/500.html'), 500
    
    # Create database tables
    with app.app_context():
        db.create_all()
        
        # Create default admin if none exists
        if Admin.query.count() == 0:
            admin = Admin(
                username='admin',
                email='admin@example.com',
                full_name='System Administrator',
                role='superadmin'
            )
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            print("Default admin created - Username: admin, Password: admin123")
    
    return app