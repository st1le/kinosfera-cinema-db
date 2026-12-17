import os
import subprocess
from datetime import datetime, timedelta, timezone
import boto3
from sqlalchemy.orm import Session
from app.config import settings
from app.models import BackupLog

def get_s3_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT,
        aws_access_key_id=settings.MINIO_ROOT_USER,
        aws_secret_access_key=settings.MINIO_ROOT_PASSWORD,
    )

def run_backup(db: Session, trigger_type: str = "manual", user_id: int | None = None) -> BackupLog:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    file_name = f"cinema_network_{ts}.sql.gz"
    local_path = f"/tmp/{file_name}"
    log = BackupLog(
        file_name=file_name,
        trigger_type=trigger_type,
        initiated_by=user_id,
        status="failed",
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    try:
        env = os.environ.copy()
        env["PGPASSWORD"] = settings.POSTGRES_PASSWORD
        cmd = (
            f"pg_dump -h {settings.DB_HOST} -p {settings.DB_PORT} "
            f"-U {settings.POSTGRES_USER} -d {settings.POSTGRES_DB} | gzip > {local_path}"
        )
        subprocess.run(cmd, shell=True, check=True, env=env)
        size_kb = max(1, os.path.getsize(local_path) // 1024)

        s3 = get_s3_client()
        existing = [b["Name"] for b in s3.list_buckets().get("Buckets", [])]
        if settings.S3_BUCKET not in existing:
            s3.create_bucket(Bucket=settings.S3_BUCKET)

        s3.upload_file(local_path, settings.S3_BUCKET, file_name)

        cutoff = datetime.now(timezone.utc) - timedelta(days=settings.BACKUP_RETENTION_DAYS)
        objs = s3.list_objects_v2(Bucket=settings.S3_BUCKET).get("Contents", [])
        for obj in objs:
            if obj["LastModified"] < cutoff:
                s3.delete_object(Bucket=settings.S3_BUCKET, Key=obj["Key"])

        log.status = "success"
        log.file_size_kb = size_kb
        log.remote_path = f"s3://{settings.S3_BUCKET}/{file_name}"
        log.finished_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        log.status = "failed"
        log.error_message = str(exc)[:1000]
        log.finished_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        if os.path.exists(local_path):
            os.remove(local_path)

    return log
