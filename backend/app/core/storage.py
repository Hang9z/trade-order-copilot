import hashlib
import io
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from minio import Minio

from app.core.config import settings


@dataclass
class StorageUploadResult:
    bucket: str
    object_key: str
    file_sha256: str
    size: int


class MinioStorageClient:
    """MinIO object storage client with SHA-256 integrity hashing."""

    def __init__(self) -> None:
        self.bucket = settings.MINIO_BUCKET
        self.client = Minio(
            endpoint=settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=settings.MINIO_SECURE,
        )

    def ensure_bucket(self) -> None:
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def upload_bytes(
        self,
        data: bytes,
        filename: str,
        content_type: str = "application/octet-stream",
        prefix: str = "uploads",
    ) -> StorageUploadResult:
        self.ensure_bucket()
        file_sha256 = hashlib.sha256(data).hexdigest()
        safe_ext = Path(filename).suffix.lower()
        date_prefix = datetime.now(timezone.utc).strftime("%Y/%m/%d")
        object_key = f"{prefix.strip('/')}/{date_prefix}/{uuid.uuid4().hex}{safe_ext}"

        self.client.put_object(
            bucket_name=self.bucket,
            object_name=object_key,
            data=io.BytesIO(data),
            length=len(data),
            content_type=content_type,
            metadata={"file-sha256": file_sha256},
        )
        return StorageUploadResult(
            bucket=self.bucket,
            object_key=object_key,
            file_sha256=file_sha256,
            size=len(data),
        )

    def download_bytes(self, object_key: str) -> bytes:
        response = self.client.get_object(self.bucket, object_key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def get_presigned_url(self, object_key: str, expires_seconds: int = 3600) -> str:
        from datetime import timedelta

        return self.client.presigned_get_object(
            self.bucket,
            object_key,
            expires=timedelta(seconds=expires_seconds),
        )


storage_client = MinioStorageClient()
