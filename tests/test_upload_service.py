from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile

from app.services.upload_service import read_source_upload, validate_filename


def test_validate_filename_accepts_code_file() -> None:
    assert validate_filename("example.py") == "example.py"


def test_validate_filename_rejects_unknown_extension() -> None:
    with pytest.raises(HTTPException) as exc:
        validate_filename("example.exe")

    assert exc.value.status_code == 400


async def test_read_source_upload_returns_text() -> None:
    upload = UploadFile(filename="example.py", file=BytesIO(b"print('hello')"))

    filename, code = await read_source_upload(upload, 100)

    assert filename == "example.py"
    assert code == "print('hello')"


async def test_read_source_upload_rejects_empty_file() -> None:
    upload = UploadFile(filename="example.py", file=BytesIO(b""))

    with pytest.raises(HTTPException) as exc:
        await read_source_upload(upload, 100)

    assert exc.value.status_code == 400


async def test_read_source_upload_rejects_oversized_file() -> None:
    upload = UploadFile(filename="example.py", file=BytesIO(b"abcdef"))

    with pytest.raises(HTTPException) as exc:
        await read_source_upload(upload, 5)

    assert exc.value.status_code == 413
