import os
from pathlib import Path

from jsonld_sanitizer import sanitize_directory


def download_s3_prefix(s3_client, bucket, s3_prefix, local_dir):
    """
    Downloads all objects under an S3 prefix to a local directory.
    """
    local_path = Path(local_dir)
    local_path.mkdir(parents=True, exist_ok=True)

    print(f"Fetching from s3://{bucket}/{s3_prefix} to {local_dir}...")

    # List objects (paginated: list_objects_v2 returns at most 1000 keys per call)
    try:
        paginator = s3_client.get_paginator("list_objects_v2")
        objects = [
            obj
            for page in paginator.paginate(Bucket=bucket, Prefix=s3_prefix)
            for obj in page.get("Contents", [])
        ]
        if not objects:
            print(f"No objects found with prefix {s3_prefix}")
            return

        for obj in objects:
            key = obj["Key"]
            if key.endswith("/"):
                continue  # Skip directories

            relative_key = key[len(s3_prefix):].lstrip("/")
            file_path = local_path / relative_key
            file_path.parent.mkdir(parents=True, exist_ok=True)

            print(f"  Downloading {key} to {file_path}")
            s3_client.download_file(bucket, key, str(file_path))

    except Exception as e:
        print(f"Error listing/downloading from S3: {e}")
        raise SystemExit(1)


def main():
    repo_root = Path(__file__).resolve().parent.parent
    content_dir = repo_root / "site_payload" / "content"
    posts_dir = content_dir / "posts"

    aws_region = os.getenv("AWS_REGION")
    aws_s3_bucket = os.getenv("AWS_S3_BUCKET")

    if os.getenv("ENABLE_S3_CONTENT_PULL") == "1" and aws_s3_bucket:
        import boto3  # Lazy import so sanitizer runs without boto3 when S3 pull is off

        s3_client = boto3.client("s3", region_name=aws_region)
        download_s3_prefix(s3_client, aws_s3_bucket, "content/posts/", str(posts_dir))
        print("Download process completed.")
    else:
        print("S3 content pull skipped (Git site_payload/content/ is authoritative).")

    # Always run full-tree JSON-LD sanitization across site_payload/content/
    # (never bypassed by early exit) so malformed JSON-LD cannot break `hugo --minify`.
    fixed = sanitize_directory(content_dir)
    for fixed_path in fixed:
        print(f"  [WARN] Removed malformed JSON-LD from {fixed_path}")
    print(f"JSON-LD check complete across {content_dir} ({len(fixed)} file(s) fixed).")


if __name__ == "__main__":
    main()
