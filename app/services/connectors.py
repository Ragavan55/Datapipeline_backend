"""
Data source connectors for external databases and storage systems
"""
from typing import Optional, Dict, Any, List
import pandas as pd
from sqlalchemy import create_engine
import requests
from urllib.parse import quote_plus


class DatabaseConnector:
    """Connect to SQL databases (PostgreSQL, MySQL, SQLite, SQL Server)"""
    
    @staticmethod
    def connect_postgresql(
        host: str,
        database: str,
        user: str,
        password: str,
        port: int = 5432,
        query: Optional[str] = None,
        table: Optional[str] = None
    ) -> pd.DataFrame:
        """Connect to PostgreSQL database"""
        try:
            import psycopg2
            HAS_PSYCOPG2 = True
        except ImportError:
            HAS_PSYCOPG2 = False
        
        # Create connection string
        password_encoded = quote_plus(password)
        conn_str = f"postgresql://{user}:{password_encoded}@{host}:{port}/{database}"
        
        engine = create_engine(conn_str)
        
        if query:
            return pd.read_sql_query(query, engine)
        elif table:
            return pd.read_sql_table(table, engine)
        else:
            raise ValueError("Either 'query' or 'table' must be provided")
    
    @staticmethod
    def connect_mysql(
        host: str,
        database: str,
        user: str,
        password: str,
        port: int = 3306,
        query: Optional[str] = None,
        table: Optional[str] = None
    ) -> pd.DataFrame:
        """Connect to MySQL database"""
        try:
            import pymysql
            pymysql.install_as_MySQLdb()
            HAS_PYMYSQL = True
        except ImportError:
            HAS_PYMYSQL = False
        
        password_encoded = quote_plus(password)
        conn_str = f"mysql+pymysql://{user}:{password_encoded}@{host}:{port}/{database}"
        
        engine = create_engine(conn_str)
        
        if query:
            return pd.read_sql_query(query, engine)
        elif table:
            return pd.read_sql_table(table, engine)
        else:
            raise ValueError("Either 'query' or 'table' must be provided")
    
    @staticmethod
    def connect_sqlite(
        database_path: str,
        query: Optional[str] = None,
        table: Optional[str] = None
    ) -> pd.DataFrame:
        """Connect to SQLite database"""
        conn_str = f"sqlite:///{database_path}"
        engine = create_engine(conn_str)
        
        if query:
            return pd.read_sql_query(query, engine)
        elif table:
            return pd.read_sql_table(table, engine)
        else:
            raise ValueError("Either 'query' or 'table' must be provided")
    
    @staticmethod
    def connect_mssql(
        host: str,
        database: str,
        user: str,
        password: str,
        port: int = 1433,
        query: Optional[str] = None,
        table: Optional[str] = None
    ) -> pd.DataFrame:
        """Connect to Microsoft SQL Server"""
        try:
            import pyodbc
            HAS_PYODBC = True
        except ImportError:
            HAS_PYODBC = False
        
        password_encoded = quote_plus(password)
        conn_str = f"mssql+pyodbc://{user}:{password_encoded}@{host}:{port}/{database}?driver=ODBC+Driver+17+for+SQL+Server"
        
        engine = create_engine(conn_str)
        
        if query:
            return pd.read_sql_query(query, engine)
        elif table:
            return pd.read_sql_table(table, engine)
        else:
            raise ValueError("Either 'query' or 'table' must be provided")


class MongoDBConnector:
    """Connect to MongoDB databases"""
    
    @staticmethod
    def connect(
        host: str,
        database: str,
        collection: str,
        user: Optional[str] = None,
        password: Optional[str] = None,
        port: int = 27017,
        query: Optional[Dict[str, Any]] = None,
        limit: int = 10000
    ) -> pd.DataFrame:
        """Connect to MongoDB and fetch data"""
        try:
            from pymongo import MongoClient
            
            # Build connection string
            if user and password:
                password_encoded = quote_plus(password)
                conn_str = f"mongodb://{user}:{password_encoded}@{host}:{port}/"
            else:
                conn_str = f"mongodb://{host}:{port}/"
            
            client = MongoClient(conn_str)
            db = client[database]
            coll = db[collection]
            
            # Fetch documents
            if query:
                cursor = coll.find(query).limit(limit)
            else:
                cursor = coll.find().limit(limit)
            
            # Convert to DataFrame
            data = list(cursor)
            client.close()
            
            if not data:
                return pd.DataFrame()
            
            return pd.DataFrame(data)
            
        except ImportError:
            raise ImportError("pymongo is not installed. Install with: pip install pymongo")


class S3Connector:
    """Connect to Amazon S3 or S3-compatible storage"""
    
    @staticmethod
    def connect(
        bucket: str,
        key: str,
        aws_access_key_id: Optional[str] = None,
        aws_secret_access_key: Optional[str] = None,
        region: str = "us-east-1",
        endpoint_url: Optional[str] = None
    ) -> bytes:
        """Download file from S3 bucket"""
        try:
            import boto3
            
            # Create S3 client
            if aws_access_key_id and aws_secret_access_key:
                s3_client = boto3.client(
                    's3',
                    aws_access_key_id=aws_access_key_id,
                    aws_secret_access_key=aws_secret_access_key,
                    region_name=region,
                    endpoint_url=endpoint_url
                )
            else:
                # Use IAM role or environment credentials
                s3_client = boto3.client('s3', region_name=region, endpoint_url=endpoint_url)
            
            # Download file
            response = s3_client.get_object(Bucket=bucket, Key=key)
            return response['Body'].read()
            
        except ImportError:
            raise ImportError("boto3 is not installed. Install with: pip install boto3")
    
    @staticmethod
    def list_files(
        bucket: str,
        prefix: str = "",
        aws_access_key_id: Optional[str] = None,
        aws_secret_access_key: Optional[str] = None,
        region: str = "us-east-1"
    ) -> List[str]:
        """List files in S3 bucket"""
        try:
            import boto3
            
            if aws_access_key_id and aws_secret_access_key:
                s3_client = boto3.client(
                    's3',
                    aws_access_key_id=aws_access_key_id,
                    aws_secret_access_key=aws_secret_access_key,
                    region_name=region
                )
            else:
                s3_client = boto3.client('s3', region_name=region)
            
            response = s3_client.list_objects_v2(Bucket=bucket, Prefix=prefix)
            
            if 'Contents' not in response:
                return []
            
            return [obj['Key'] for obj in response['Contents']]
            
        except ImportError:
            raise ImportError("boto3 is not installed. Install with: pip install boto3")


class RESTAPIConnector:
    """Connect to REST APIs"""
    
    @staticmethod
    def connect(
        url: str,
        method: str = "GET",
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        auth_type: Optional[str] = None,
        api_key: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        data_path: Optional[str] = None
    ) -> pd.DataFrame:
        """
        Connect to REST API and fetch data
        
        Args:
            url: API endpoint URL
            method: HTTP method (GET, POST)
            headers: Custom headers
            params: Query parameters
            auth_type: 'api_key', 'basic', 'bearer', or None
            api_key: API key for Bearer or custom header auth
            username: Username for Basic auth
            password: Password for Basic auth
            data_path: JSON path to extract data (e.g., 'data.results')
        """
        # Prepare headers
        req_headers = headers or {}
        
        # Handle authentication
        auth = None
        if auth_type == "api_key" and api_key:
            req_headers['Authorization'] = f'Bearer {api_key}'
        elif auth_type == "bearer" and api_key:
            req_headers['Authorization'] = f'Bearer {api_key}'
        elif auth_type == "basic" and username and password:
            from requests.auth import HTTPBasicAuth
            auth = HTTPBasicAuth(username, password)
        
        # Make request
        response = requests.request(
            method=method,
            url=url,
            headers=req_headers,
            params=params,
            auth=auth,
            timeout=30
        )
        response.raise_for_status()
        
        # Parse response
        data = response.json()
        
        # Extract data from nested path if provided
        if data_path:
            for key in data_path.split('.'):
                data = data.get(key, data)
        
        # Convert to DataFrame
        if isinstance(data, list):
            return pd.DataFrame(data)
        elif isinstance(data, dict):
            return pd.DataFrame([data])
        else:
            raise ValueError("API response is not JSON array or object")


class GoogleSheetsConnector:
    """Connect to Google Sheets"""
    
    @staticmethod
    def connect(
        spreadsheet_id: str,
        sheet_name: str = "Sheet1",
        credentials_json: Optional[Dict[str, Any]] = None,
        api_key: Optional[str] = None
    ) -> pd.DataFrame:
        """
        Connect to Google Sheets
        
        Args:
            spreadsheet_id: Google Sheets ID from URL
            sheet_name: Name of the sheet tab
            credentials_json: Service account credentials JSON
            api_key: Google API key (simpler but limited)
        """
        try:
            from googleapiclient.discovery import build
            from google.oauth2 import service_account
            
            if credentials_json:
                # Use service account
                credentials = service_account.Credentials.from_service_account_info(
                    credentials_json,
                    scopes=['https://www.googleapis.com/auth/spreadsheets.readonly']
                )
                service = build('sheets', 'v4', credentials=credentials)
            elif api_key:
                # Use API key (public sheets only)
                service = build('sheets', 'v4', developerKey=api_key)
            else:
                raise ValueError("Either credentials_json or api_key must be provided")
            
            # Fetch data
            result = service.spreadsheets().values().get(
                spreadsheetId=spreadsheet_id,
                range=sheet_name
            ).execute()
            
            values = result.get('values', [])
            
            if not values:
                return pd.DataFrame()
            
            # First row as header
            return pd.DataFrame(values[1:], columns=values[0])
            
        except ImportError:
            raise ImportError("google-api-python-client is not installed. Install with: pip install google-api-python-client google-auth")


class FTPConnector:
    """Connect to FTP/SFTP servers"""
    
    @staticmethod
    def connect_sftp(
        host: str,
        remote_path: str,
        username: str,
        password: Optional[str] = None,
        private_key_path: Optional[str] = None,
        port: int = 22
    ) -> bytes:
        """Connect to SFTP server and download file"""
        try:
            import paramiko
            
            transport = paramiko.Transport((host, port))
            
            if private_key_path:
                private_key = paramiko.RSAKey.from_private_key_file(private_key_path)
                transport.connect(username=username, pkey=private_key)
            else:
                transport.connect(username=username, password=password)
            
            sftp = paramiko.SFTPClient.from_transport(transport)
            
            # Download file to memory
            with sftp.file(remote_path, 'r') as remote_file:
                data = remote_file.read()
            
            sftp.close()
            transport.close()
            
            return data
            
        except ImportError:
            raise ImportError("paramiko is not installed. Install with: pip install paramiko")
