"""S3-compatible object store access for the worker (minio-go compatible endpoints)."""
import io

from minio import Minio

from config import Config


class ObjectStore:
    def __init__(self, cfg: Config) -> None:
        self.client = Minio(
            cfg.s3_endpoint,
            access_key=cfg.s3_access_key,
            secret_key=cfg.s3_secret_key,
            secure=cfg.s3_secure,
        )
        self.bucket = cfg.s3_bucket
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def get_bytes(self, key: str) -> bytes:
        response = self.client.get_object(self.bucket, key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def put_bytes(self, key: str, data: bytes) -> None:
        self.client.put_object(
            self.bucket, key, io.BytesIO(data), len(data),
            content_type="application/octet-stream",
        )

    def delete(self, key: str) -> None:
        self.client.remove_object(self.bucket, key)
