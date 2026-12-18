"""Accès au stockage S3 (RustFS en local, n'importe quel service compatible S3 sinon)."""
import os
from pathlib import Path

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

BUCKETS = ["raw", "dataset", "preprocessed"]


class BucketNotFoundError(Exception):
    """Le bucket demandé n'existe pas."""


def s3_client():
    return boto3.client(
        "s3",
        endpoint_url=os.getenv("S3_ENDPOINT_URL", "http://localhost:9000"),
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
        config=Config(s3={"addressing_style": "path"}),
    )


def bucket_exists(client, bucket: str) -> bool:
    try:
        client.head_bucket(Bucket=bucket)
        return True
    except ClientError as e:
        if e.response["ResponseMetadata"]["HTTPStatusCode"] == 404:
            return False
        raise


def ensure_bucket(client, bucket: str) -> None:
    if not bucket_exists(client, bucket):
        client.create_bucket(Bucket=bucket)
        print(f"🪣 bucket créé : {bucket}")


def push_data(bucket: str, local_path, client=None) -> int:
    """Envoie récursivement `local_path` dans le bucket, en conservant l'arborescence."""
    client = client or s3_client()
    local_dir = Path(local_path)
    if not local_dir.is_dir():
        raise FileNotFoundError(f"dossier local introuvable : {local_dir}")
    if not bucket_exists(client, bucket):
        raise BucketNotFoundError(bucket)
    files = [f for f in sorted(local_dir.rglob("*")) if f.is_file() and f.name != ".gitignore"]
    for f in files:
        key = f.relative_to(local_dir).as_posix()
        client.upload_file(str(f), bucket, key)
        print(f"📤 {bucket}/{key}")
    return len(files)


def pull_data(bucket: str, local_dest, client=None) -> int:
    """Télécharge tout le bucket dans `local_dest`, en conservant l'arborescence."""
    client = client or s3_client()
    local_dir = Path(local_dest)
    if not bucket_exists(client, bucket):
        raise BucketNotFoundError(bucket)
    local_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for obj in page.get("Contents", []):
            if obj["Key"].endswith("/"):
                continue
            dest = local_dir / obj["Key"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            client.download_file(bucket, obj["Key"], str(dest))
            print(f"📥 {bucket}/{obj['Key']}")
            count += 1
    return count
