import requests
import base64
from datetime import datetime
from flask import current_app

class MpesaAPI:
    def __init__(self):
        self.consumer_key = current_app.config['MPESA_CONSUMER_KEY']
        self.consumer_secret = current_app.config['MPESA_CONSUMER_SECRET']
        self.passkey = current_app.config['MPESA_PASSKEY']
        self.shortcode = current_app.config['MPESA_SHORTCODE']
        self.callback_url = current_app.config['MPESA_CALLBACK_URL']
        
        if current_app.config.get('MPESA_ENV') == 'production':
            self.base_url = 'https://api.safaricom.co.ke'
        else:
            self.base_url = 'https://sandbox.safaricom.co.ke'
            
    def get_access_token(self):
        """Get OAuth access token"""
        api_url = f"{self.base_url}/oauth/v1/generate?grant_type=client_credentials"
        
        # Create Basic Auth string
        auth_string = f"{self.consumer_key}:{self.consumer_secret}"
        encoded_auth = base64.b64encode(auth_string.encode()).decode('utf-8')
        
        headers = {
            'Authorization': f'Basic {encoded_auth}'
        }
        
        try:
            response = requests.get(api_url, headers=headers)
            response.raise_for_status()
            access_token = response.json()['access_token']
            return access_token
        except Exception as e:
            current_app.logger.error(f"M-Pesa Token Error: {str(e)}")
            raise

    def stk_push(self, phone_number, amount, account_reference, transaction_desc):
        """Initiate STK Push"""
        token = self.get_access_token()
        api_url = f"{self.base_url}/mpesa/stkpush/v1/processrequest"
        
        # Format phone number (must start with 254)
        if phone_number.startswith('0'):
            phone_number = '254' + phone_number[1:]
        elif phone_number.startswith('+254'):
            phone_number = phone_number[1:]
            
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        password_str = f"{self.shortcode}{self.passkey}{timestamp}"
        password = base64.b64encode(password_str.encode()).decode('utf-8')
        
        headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": "CustomerPayBillOnline",
            "Amount": int(amount),
            "PartyA": phone_number,
            "PartyB": self.shortcode,
            "PhoneNumber": phone_number,
            "CallBackURL": self.callback_url,
            "AccountReference": account_reference[:12], # Max 12 chars
            "TransactionDesc": transaction_desc[:13] # Max 13 chars
        }
        
        try:
            response = requests.post(api_url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            current_app.logger.error(f"M-Pesa STK Push Error: {str(e)}")
            # Log response body for debugging if possible
            if 'response' in locals() and hasattr(response, 'text'):
                 current_app.logger.error(f"Response: {response.text}")
            raise
