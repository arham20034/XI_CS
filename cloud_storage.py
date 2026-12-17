"""Small Supabase Storage client for files used by serverless deployments."""

from __future__ import annotations

import os
from urllib.parse import quote, unquote

import requests


class SupabaseStorage:
    def __init__(self) -> None:
        self.base_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
        self.service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
        self.bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "xi-files")

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.service_key)

    def _headers(self, content_type: str = "application/octet-stream") -> dict[str, str]:
        if not self.enabled:
            raise RuntimeError("Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY to enable file storage.")
        return {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": content_type,
        }

    def _object_url(self, key: str) -> str:
        return (
            f"{self.base_url}/storage/v1/object/"
            f"{quote(self.bucket, safe='')}/{quote(key.lstrip('/'), safe='/')}"
        )

    def upload(self, key: str, content: bytes, content_type: str = "application/octet-stream") -> str:
        response = requests.post(
            self._object_url(key),
            headers={**self._headers(content_type), "x-upsert": "true"},
            data=content,
            timeout=60,
        )
        response.raise_for_status()
        return f"supabase://{self.bucket}/{key.lstrip('/')}"

    def create_signed_upload(self, key: str) -> tuple[str, str]:
        endpoint = (
            f"{self.base_url}/storage/v1/object/upload/sign/"
            f"{quote(self.bucket, safe='')}/{quote(key.lstrip('/'), safe='/')}"
        )
        response = requests.post(
            endpoint,
            headers=self._headers(),
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()
        token = str(result.get("token", ""))
        if not token:
            raise RuntimeError("Supabase did not return a signed upload URL.")
        upload_url = f"{endpoint}?token={quote(token, safe='')}"
        return upload_url, f"supabase://{self.bucket}/{key.lstrip('/')}"

    def download(self, reference: str) -> bytes:
        bucket, key = self._parse_reference(reference)
        url = f"{self.base_url}/storage/v1/object/{quote(bucket, safe='')}/{quote(key, safe='/')}"
        response = requests.get(url, headers=self._headers(), timeout=60)
        response.raise_for_status()
        return response.content

    def create_signed_download(self, reference: str, expires_in: int = 300) -> str:
        bucket, key = self._parse_reference(reference)
        endpoint = (
            f"{self.base_url}/storage/v1/object/sign/"
            f"{quote(bucket, safe='')}/{quote(key, safe='/')}"
        )
        response = requests.post(
            endpoint,
            headers=self._headers("application/json"),
            json={"expiresIn": int(expires_in)},
            timeout=30,
        )
        response.raise_for_status()
        signed_path = str(response.json().get("signedURL", ""))
        if not signed_path:
            raise RuntimeError("Supabase did not return a signed download URL.")
        return f"{self.base_url}/storage/v1{signed_path}"

    def delete(self, reference: str) -> None:
        bucket, key = self._parse_reference(reference)
        url = f"{self.base_url}/storage/v1/object/{quote(bucket, safe='')}"
        response = requests.delete(
            url,
            headers=self._headers("application/json"),
            json={"prefixes": [key]},
            timeout=60,
        )
        if response.status_code not in (200, 204, 404):
            response.raise_for_status()

    @staticmethod
    def is_reference(value: str) -> bool:
        return str(value).startswith("supabase://")

    @staticmethod
    def _parse_reference(reference: str) -> tuple[str, str]:
        raw = str(reference)[len("supabase://") :]
        bucket, _, key = raw.partition("/")
        if not bucket or not key:
            raise ValueError("Invalid Supabase Storage reference.")
        return unquote(bucket), unquote(key)
