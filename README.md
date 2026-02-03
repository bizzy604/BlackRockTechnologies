# WiFi Billing System

A comprehensive WiFi hotspot billing and management system for MikroTik routers. Built with Flask, Python, and MikroTik REST API.

## Features

### Core Functionality
- ✅ **User Management**: Create, edit, disable, and delete WiFi users
- ✅ **Account-based Access**: Username/password authentication
- ✅ **Time-based Billing**: Hour, day, week, and month packages
- ✅ **Package Management**: Create custom internet packages with different speeds and prices
- ✅ **Session Monitoring**: Real-time tracking of active sessions
- ✅ **Automatic Expiry**: Auto-disconnect users when time expires
- ✅ **MikroTik Integration**: Full REST API integration with MikroTik routers

### Admin Features
- 📊 **Dashboard**: Real-time statistics and charts
- 👥 **User Management**: Add time, view sessions, disconnect users
- 📦 **Package Management**: Configure pricing and bandwidth limits
- 💰 **Revenue Tracking**: Daily, weekly, and monthly reports
- 📈 **Analytics**: User growth, session statistics, peak usage hours
- 🎫 **Voucher System**: Generate and manage voucher codes
- 👮 **Multi-admin Support**: Role-based access control
- 📝 **System Logs**: Audit trail of all activities

### Technical Features
- 🔄 **Background Monitoring**: Automatic session sync every minute
- 🗄️ **SQLite Database**: Easy setup, no external database required
- 🎨 **Modern UI**: Bootstrap 5 responsive interface
- 📱 **Mobile Friendly**: Works on all devices
- 🔐 **Secure**: Password hashing, session management
- 🚀 **Production Ready**: Gunicorn WSGI server support

## Requirements

- Python 3.8+
- MikroTik Router with RouterOS 7.0+ (with REST API enabled)
- Linux server (Ubuntu/Debian recommended)
- 1GB RAM minimum, 2GB recommended
- 10GB disk space

## Installation

### 1. Clone or Extract the System

```bash
cd /opt
# If you have the zip file
unzip wifi-billing-system.zip
# Or if you're cloning
git clone https://github.com/yourusername/wifi-billing-system.git

cd wifi-billing-system
```

### 2. Install Python Dependencies

```bash
# Install Python 3 and pip if not already installed
sudo apt update
sudo apt install python3 python3-pip python3-venv -y

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install requirements
pip install --break-system-packages -r requirements.txt
```

### 3. Configure MikroTik Router

#### Enable REST API on MikroTik

Connect to your MikroTik router via SSH or Winbox and run:

```
/ip service
set www-ssl disabled=no
set www-ssl port=443

# Or use HTTP (not recommended for production)
/ip service
set www disabled=no
set www port=80
```

#### Create API User (Optional - Recommended)

```
/user add name=apiuser password=YourStrongPassword group=full
```

### 4. Configure the System

Create a `.env` file:

```bash
cp .env.example .env
nano .env
```

Edit the following settings:

```bash
# Flask Configuration
FLASK_ENV=production
SECRET_KEY=your-very-secret-key-change-this

# MikroTik Configuration
MIKROTIK_HOST=192.168.88.1
MIKROTIK_USERNAME=admin
MIKROTIK_PASSWORD=your-mikrotik-password
MIKROTIK_PORT=443
MIKROTIK_USE_SSL=True

# Database
DATABASE_URL=sqlite:///instance/wifi_billing.db
```

### 5. Initialize the Database

```bash
# Activate virtual environment if not already active
source venv/bin/activate

# Create database tables
flask db upgrade

# Or use the initialization command
python run.py init-db

# Create default admin (if not exists)
# Default credentials: username=admin, password=admin123

# Initialize default packages
python run.py init-packages
```

### 6. Run the Application

#### Development Mode

```bash
source venv/bin/activate
python run.py
```

The application will be available at `http://your-server-ip:5000`

#### Production Mode with Gunicorn

```bash
# Install gunicorn if not already installed
pip install gunicorn

# Run with gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 run:app
```

#### Using Systemd Service (Recommended for Production)

Create a systemd service file:

```bash
sudo nano /etc/systemd/system/wifi-billing.service
```

Add the following content:

```ini
[Unit]
Description=WiFi Billing System
After=network.target

[Service]
Type=notify
User=root
WorkingDirectory=/opt/wifi-billing-system
Environment="PATH=/opt/wifi-billing-system/venv/bin"
ExecStart=/opt/wifi-billing-system/venv/bin/gunicorn -w 4 -b 0.0.0.0:5000 run:app --timeout 120
Restart=always

[Install]
WantedBy=multi-user.target
```

Enable and start the service:

```bash
sudo systemctl daemon-reload
sudo systemctl enable wifi-billing
sudo systemctl start wifi-billing
sudo systemctl status wifi-billing
```

### 7. Setup Nginx Reverse Proxy (Optional but Recommended)

```bash
sudo apt install nginx -y
sudo nano /etc/nginx/sites-available/wifi-billing
```

Add:

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

Enable and restart:

```bash
sudo ln -s /etc/nginx/sites-available/wifi-billing /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

## Usage

### First Login

1. Access the system at `http://your-server-ip:5000` (or your domain)
2. Login with default credentials:
   - **Username**: `admin`
   - **Password**: `admin123`
3. **IMPORTANT**: Change the admin password immediately!
   - Go to Profile → Change Password

### Adding Users

1. Go to **Users** → **Add New User**
2. Fill in user details:
   - Username (auto-generated if left empty)
   - Password (auto-generated if left empty)
   - Full Name (optional)
   - Email and Phone (optional)
   - **Select Package** (required)
   - Payment Method
3. Click **Create User**
4. Note the username and password to give to the customer

### Managing Packages

1. Go to **Packages** → **Add Package**
2. Configure:
   - Package Name (e.g., "1 Hour", "Daily", "Weekly")
   - Duration in hours
   - Price
   - Bandwidth limit (e.g., "2M/2M" for 2Mbps upload/download)
3. Click **Create Package**

### Monitoring Sessions

- **Dashboard**: Overview of system statistics
- **Active Sessions**: See who's online right now
- **Session History**: View past sessions and usage

### Reports

- **Revenue Report**: Filter by date range, export to CSV
- **User Report**: New registrations, top users
- **Session Report**: Peak hours, data usage

### Generating Vouchers

1. Go to **Vouchers** → **Generate Vouchers**
2. Select package and quantity
3. Download or print voucher codes
4. Users can redeem codes through the user portal

## Configuration

### Default Packages

Edit `config/config.py` to change default packages:

```python
DEFAULT_PACKAGES = [
    {'name': '1 Hour', 'duration_hours': 1, 'price': 50, 'bandwidth': '2M/2M'},
    # Add more packages...
]
```

### Monitoring Interval

Change how often the system checks active sessions:

```python
MONITOR_INTERVAL = 60  # seconds
```

### Currency

The system uses KSh (Kenya Shillings) by default. To change:

1. Edit templates (search for "KSh" and replace)
2. Or add a currency configuration option

## Troubleshooting

### Can't Connect to MikroTik

1. Check if REST API is enabled:
   ```
   /ip service print
   ```
2. Verify IP address and credentials in `.env`
3. Check firewall rules allow connection from your server
4. For SSL errors, try setting `MIKROTIK_USE_SSL=False`

### Users Not Syncing

1. Check MikroTik connection in Dashboard
2. Go to Settings and test connection
3. Manually sync: Users → Sync with MikroTik

### Session Monitoring Not Working

1. Check if monitoring service is running:
   ```bash
   sudo systemctl status wifi-billing
   ```
2. View logs:
   ```bash
   sudo journalctl -u wifi-billing -f
   ```

### Database Issues

Backup and reset database:

```bash
# Backup current database
cp instance/wifi_billing.db instance/wifi_billing.db.backup

# Reset (WARNING: This deletes all data!)
rm instance/wifi_billing.db
python run.py init-db
python run.py init-packages
```

## Security Recommendations

1. **Change Default Password**: Immediately after first login
2. **Use Strong Passwords**: For both admin and MikroTik
3. **Enable HTTPS**: Use Let's Encrypt with Nginx
4. **Firewall**: Restrict access to port 5000, only allow Nginx
5. **Regular Backups**: Backup database regularly
6. **Update Regularly**: Keep system and dependencies updated

## Backup

### Backup Database

```bash
# Manual backup
cp instance/wifi_billing.db /backup/wifi_billing_$(date +%Y%m%d).db

# Automated daily backup (cron)
0 2 * * * cp /opt/wifi-billing-system/instance/wifi_billing.db /backup/wifi_billing_$(date +\%Y\%m\%d).db
```

### Restore Database

```bash
cp /backup/wifi_billing_20240130.db instance/wifi_billing.db
sudo systemctl restart wifi-billing
```

## API Documentation

### Authentication

All API endpoints require authentication via Flask-Login session.

### Endpoints

```
GET  /api/users              # List all users
GET  /api/users/<id>         # Get user details
GET  /api/packages           # List active packages
GET  /api/sessions/active    # Get active sessions
POST /api/vouchers/generate  # Generate vouchers
POST /api/vouchers/redeem    # Redeem voucher (public)
GET  /api/stats              # System statistics
```

## Support

For issues, questions, or feature requests:
- Check the troubleshooting section
- Review MikroTik RouterOS documentation
- Check system logs

## License

This project is licensed under the MIT License.

## Acknowledgments

- MikroTik for their excellent RouterOS platform
- Flask framework and community
- Bootstrap for the UI framework
