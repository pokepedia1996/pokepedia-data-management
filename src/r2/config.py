"""Shared Cloudflare R2 configuration and boto3 client factory."""
import os

import boto3
from dotenv import load_dotenv

load_dotenv()

R2_ACCOUNT_ID = os.environ["R2_ACCOUNT_ID"]
R2_ACCESS_KEY_ID = os.environ["R2_ACCESS_KEY_ID"]
R2_SECRET_ACCESS_KEY = os.environ["R2_SECRET_ACCESS_KEY"]
_BUCKET_URLS = {
    "pack-images": os.environ["R2_PUBLIC_URL_PACK_IMAGES"].rstrip("/"),
    "set-symbols": os.environ["R2_PUBLIC_URL_SET_SYMBOLS"].rstrip("/"),
    "card-images": os.environ["R2_PUBLIC_URL_CARD_IMAGES"].rstrip("/"),
}

SUPABASE_PROJECT_ID = os.environ["SUPABASE_PROJECT_ID"]
SUPABASE_ACCESS_TOKEN = os.environ["SUPABASE_ACCESS_TOKEN"]
SUPABASE_MGMT_API = f"https://api.supabase.com/v1/projects/{SUPABASE_PROJECT_ID}"

BUCKET_PACK_IMAGES = "pack-images"
BUCKET_SET_SYMBOLS = "set-symbols"
BUCKET_CARD_IMAGES = "card-images"


def get_r2_client():
    """Create a boto3 S3 client configured for Cloudflare R2."""
    return boto3.client(
        "s3",
        endpoint_url=f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        aws_access_key_id=R2_ACCESS_KEY_ID,
        aws_secret_access_key=R2_SECRET_ACCESS_KEY,
        region_name="auto",
    )


def public_url(bucket: str, key: str) -> str:
    """Build the public URL for an R2 object."""
    return f"{_BUCKET_URLS[bucket]}/{key}"
