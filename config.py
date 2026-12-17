import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-me")
    AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
    AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "local")
    AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "local")
    # Set DYNAMODB_ENDPOINT_URL for DynamoDB Local (e.g. http://localhost:8000).
    # Leave empty/unset when connecting to real AWS DynamoDB.
    DYNAMODB_ENDPOINT_URL = os.getenv("DYNAMODB_ENDPOINT_URL", "")
    TABLE_PREFIX = os.getenv("DYNAMODB_TABLE_PREFIX", "blissful_abodes_")
