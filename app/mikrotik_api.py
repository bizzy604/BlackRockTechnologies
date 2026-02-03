import requests
from requests.auth import HTTPBasicAuth
import urllib3
from datetime import datetime, timedelta

# Disable SSL warnings for development (remove in production with valid certificates)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class MikroTikAPI:
    """MikroTik RouterOS REST API Client"""
    
    def __init__(self, host, username, password, port=443, use_ssl=True):
        self.host = host
        self.username = username
        self.password = password
        self.port = port
        self.use_ssl = use_ssl
        self.base_url = f"{'https' if use_ssl else 'http'}://{host}:{port}/rest"
        self.auth = HTTPBasicAuth(username, password)
        self.session = requests.Session()
        self.session.verify = False  # For self-signed certificates
        
    def _request(self, method, endpoint, data=None, params=None):
        """Make API request to MikroTik"""
        url = f"{self.base_url}{endpoint}"
        
        try:
            if method == 'GET':
                response = self.session.get(url, auth=self.auth, params=params, timeout=10)
            elif method == 'POST':
                response = self.session.post(url, auth=self.auth, json=data, timeout=10)
            elif method == 'PATCH':
                response = self.session.patch(url, auth=self.auth, json=data, timeout=10)
            elif method == 'PUT':
                response = self.session.put(url, auth=self.auth, json=data, timeout=10)
            elif method == 'DELETE':
                response = self.session.delete(url, auth=self.auth, timeout=10)
            else:
                raise ValueError(f"Unsupported method: {method}")
            
            response.raise_for_status()
            
            # Return empty dict for successful requests with no content
            if response.status_code == 204 or not response.content:
                return {}
            
            return response.json()
            
        except requests.exceptions.RequestException as e:
            print(f"MikroTik API Error: {e}")
            return None
    
    # ==================== Hotspot User Management ====================
    
    def add_hotspot_user(self, username, password, profile='default', limit_uptime=None, comment=None):
        """
        Add a new hotspot user
        
        Args:
            username: User's username
            password: User's password
            profile: Hotspot profile (controls bandwidth, etc.)
            limit_uptime: Time limit (e.g., "1h", "24h", "7d")
            comment: Optional comment
        """
        data = {
            'name': username,
            'password': password,
            'profile': profile
        }
        
        if limit_uptime:
            data['limit-uptime'] = limit_uptime
        
        if comment:
            data['comment'] = comment
        
        result = self._request('PUT', '/ip/hotspot/user', data=data)
        return result
    
    def get_hotspot_users(self, username=None):
        """Get hotspot user(s)"""
        if username:
            result = self._request('GET', f'/ip/hotspot/user/{username}')
        else:
            result = self._request('GET', '/ip/hotspot/user')
        return result
    
    def update_hotspot_user(self, username, **kwargs):
        """
        Update hotspot user settings
        
        Possible kwargs:
            password, profile, limit-uptime, disabled, comment
        """
        # Get user ID first
        users = self.get_hotspot_users(username)
        if not users:
            return None
        
        user_id = users[0].get('.id') if isinstance(users, list) else users.get('.id')
        if not user_id:
            return None
        
        # Update user
        result = self._request('PATCH', f'/ip/hotspot/user/{user_id}', data=kwargs)
        return result
    
    def delete_hotspot_user(self, username):
        """Delete a hotspot user"""
        # Get user ID first
        users = self.get_hotspot_users(username)
        if not users:
            return False
        
        user_id = users[0].get('.id') if isinstance(users, list) else users.get('.id')
        if not user_id:
            return False
        
        result = self._request('DELETE', f'/ip/hotspot/user/{user_id}')
        return result is not None
    
    def enable_user(self, username):
        """Enable a hotspot user"""
        return self.update_hotspot_user(username, disabled='false')
    
    def disable_user(self, username):
        """Disable a hotspot user"""
        return self.update_hotspot_user(username, disabled='true')
    
    # ==================== Active Sessions ====================
    
    def get_active_sessions(self, username=None):
        """Get active hotspot sessions"""
        result = self._request('GET', '/ip/hotspot/active')
        
        if not result:
            return []
        
        # Filter by username if provided
        if username:
            sessions = [s for s in result if s.get('user') == username]
            return sessions
        
        return result
    
    def disconnect_user(self, username):
        """Disconnect an active user session"""
        sessions = self.get_active_sessions(username)
        
        if not sessions:
            return False
        
        success = True
        for session in sessions:
            session_id = session.get('.id')
            if session_id:
                result = self._request('DELETE', f'/ip/hotspot/active/{session_id}')
                if result is None:
                    success = False
        
        return success
    
    def get_session_details(self, username):
        """Get detailed session information for a user"""
        sessions = self.get_active_sessions(username)
        
        if not sessions:
            return None
        
        # Return the first active session
        session = sessions[0]
        
        return {
            'username': session.get('user'),
            'mac_address': session.get('mac-address'),
            'ip_address': session.get('address'),
            'uptime': session.get('uptime'),
            'bytes_in': int(session.get('bytes-in', 0)),
            'bytes_out': int(session.get('bytes-out', 0)),
            'login_time': session.get('login-by')
        }
    
    # ==================== User Profiles ====================
    
    def create_user_profile(self, name, rate_limit=None, shared_users=1, keepalive_timeout='2m'):
        """
        Create a hotspot user profile
        
        Args:
            name: Profile name
            rate_limit: Bandwidth limit (e.g., "2M/2M", "5M/10M")
            shared_users: Number of concurrent logins allowed
            keepalive_timeout: Session timeout
        """
        data = {
            'name': name,
            'shared-users': str(shared_users),
            'keepalive-timeout': keepalive_timeout
        }
        
        if rate_limit:
            data['rate-limit'] = rate_limit
        
        result = self._request('PUT', '/ip/hotspot/user/profile', data=data)
        return result
    
    def get_user_profiles(self):
        """Get all hotspot user profiles"""
        result = self._request('GET', '/ip/hotspot/user/profile')
        return result
    
    def delete_user_profile(self, name):
        """Delete a user profile"""
        profiles = self.get_user_profiles()
        if not profiles:
            return False
        
        # Find profile by name
        profile_id = None
        for profile in profiles:
            if profile.get('name') == name:
                profile_id = profile.get('.id')
                break
        
        if not profile_id:
            return False
        
        result = self._request('DELETE', f'/ip/hotspot/user/profile/{profile_id}')
        return result is not None
    
    # ==================== System Information ====================
    
    def get_system_identity(self):
        """Get router identity"""
        result = self._request('GET', '/system/identity')
        return result
    
    def get_system_resource(self):
        """Get system resources (CPU, memory, uptime)"""
        result = self._request('GET', '/system/resource')
        return result
    
    def get_interfaces(self):
        """Get network interfaces"""
        result = self._request('GET', '/interface')
        return result
    
    # ==================== Helper Methods ====================
    
    def test_connection(self):
        """Test if API connection works"""
        try:
            result = self.get_system_identity()
            return result is not None
        except:
            return False
    
    def format_uptime(self, uptime_str):
        """Convert MikroTik uptime format to minutes"""
        if not uptime_str:
            return 0
        
        # Parse formats like "1h2m3s" or "2d3h4m"
        total_minutes = 0
        
        import re
        days = re.search(r'(\d+)d', uptime_str)
        hours = re.search(r'(\d+)h', uptime_str)
        minutes = re.search(r'(\d+)m', uptime_str)
        
        if days:
            total_minutes += int(days.group(1)) * 24 * 60
        if hours:
            total_minutes += int(hours.group(1)) * 60
        if minutes:
            total_minutes += int(minutes.group(1))
        
        return total_minutes
    
    def format_time_limit(self, hours):
        """Convert hours to MikroTik time format"""
        if hours < 1:
            return f"{int(hours * 60)}m"
        elif hours < 24:
            return f"{int(hours)}h"
        else:
            days = int(hours // 24)
            remaining_hours = int(hours % 24)
            if remaining_hours > 0:
                return f"{days}d{remaining_hours}h"
            return f"{days}d"