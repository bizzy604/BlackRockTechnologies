# Quick Start Guide - WiFi Billing System

This guide will get you up and running in 10 minutes!

## Prerequisites Checklist

- [ ] Linux server (Ubuntu/Debian recommended)
- [ ] Python 3.8 or higher installed
- [ ] MikroTik router with admin access
- [ ] Router's IP address and credentials

## 5-Step Quick Installation

### Step 1: Extract and Navigate

```bash
cd /opt
unzip wifi-billing-system.zip
cd wifi-billing-system
```

### Step 2: Install Dependencies

```bash
# Install Python and create virtual environment
sudo apt update && sudo apt install python3 python3-pip python3-venv -y
python3 -m venv venv
source venv/bin/activate
pip install --break-system-packages -r requirements.txt
```

### Step 3: Configure MikroTik

On your MikroTik router, run these commands:

```
/ip service
set www-ssl disabled=no
```

### Step 4: Configure System

```bash
# Copy environment file
cp .env.example .env

# Edit configuration
nano .env
```

**Minimum required changes:**
```bash
MIKROTIK_HOST=192.168.88.1     # Your router IP
MIKROTIK_USERNAME=admin          # Your router username  
MIKROTIK_PASSWORD=yourpassword   # Your router password
SECRET_KEY=change-this-to-random-string
```

Save and exit (Ctrl+X, then Y, then Enter)

### Step 5: Initialize and Run

```bash
# Initialize database
python run.py init-db
python run.py init-packages

# Run the application
python run.py
```

Access the system at: `http://your-server-ip:5000`

**Default Login:**
- Username: `admin`
- Password: `admin123`

## Quick Test

1. Login with default credentials
2. Go to **Packages** and verify default packages are loaded
3. Go to **Settings** and test MikroTik connection
4. If connection successful, create a test user:
   - Go to **Users** → **Add New User**
   - Leave username and password empty (will auto-generate)
   - Select "1 Hour" package
   - Click **Create User**
5. Note the generated credentials
6. Try connecting to your WiFi hotspot with those credentials

## Production Deployment

For production use, install as a systemd service:

```bash
# Create service file
sudo tee /etc/systemd/system/wifi-billing.service > /dev/null <<EOF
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
EOF

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable wifi-billing
sudo systemctl start wifi-billing
```

Check status: `sudo systemctl status wifi-billing`

## Common Issues

### Can't connect to MikroTik?

1. Check if REST API is enabled:
   ```
   /ip service print
   ```
   Look for `www-ssl` with `port: 443` and `disabled: no`

2. Test connection from server:
   ```bash
   curl -k -u admin:password https://192.168.88.1/rest/system/identity
   ```

3. Check firewall rules on MikroTik

### Users not appearing?

- Make sure hotspot is configured on MikroTik
- Go to Settings in the system and test connection
- Click "Sync with MikroTik" on Users page

### Session monitoring not working?

- Check if the monitoring service is running
- View logs: `tail -f logs/app.log` (if configured)
- Restart the service

## Next Steps

1. **Change admin password**: Profile → Change Password
2. **Customize packages**: Add/edit packages as needed
3. **Setup backup**: Configure regular database backups
4. **Configure Nginx**: For production SSL/HTTPS
5. **Read full documentation**: See README.md for complete guide

## Quick Reference

### Important URLs
- Dashboard: http://your-ip:5000/admin/dashboard
- Users: http://your-ip:5000/users
- Active Sessions: http://your-ip:5000/sessions/active

### Important Commands
```bash
# Start service
sudo systemctl start wifi-billing

# Stop service
sudo systemctl stop wifi-billing

# View logs
sudo journalctl -u wifi-billing -f

# Restart service
sudo systemctl restart wifi-billing

# Database backup
cp instance/wifi_billing.db backup/wifi_billing_$(date +%Y%m%d).db
```

### API Quick Test
```bash
# Get active sessions (after login)
curl http://localhost:5000/api/sessions/active

# Get statistics
curl http://localhost:5000/api/stats
```

## Support

For detailed information, see:
- **README.md** - Complete documentation
- **Troubleshooting section** - Common problems and solutions
- **MikroTik docs** - https://help.mikrotik.com

## Security Reminder

🔒 **IMPORTANT**: Change these immediately:
1. Default admin password (admin123)
2. SECRET_KEY in .env file
3. MikroTik admin password (if using default)

Happy billing! 🚀
