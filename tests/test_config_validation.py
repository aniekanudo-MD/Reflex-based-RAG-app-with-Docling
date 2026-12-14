import pytest

from RAG_app.core.config import ConfigurationError, Settings
from RAG_app.core.validation import (
    UploadValidationError,
    sanitize_filename,
    validate_upload,
)


def make_settings(**overrides):
    data = {
        "max_upload_bytes": 1024,
        "max_files_per_session": 2,
        "embedding_batch_size": 100,
        "embedding_rpm_limit": 5,
        "embedding_max_retries": 3,
    }
    data.update(overrides)
    return Settings(**data)


def test_settings_from_env_parses_values():
    settings = Settings.from_env(
        {
            "GEMINI_MODEL": "test-model",
            "EMBEDDING_BATCH_SIZE": "25",
            "EMBEDDING_RPM_LIMIT": "2.5",
            "EMBEDDING_MAX_RETRIES": "4",
            "MAX_UPLOAD_MB": "2",
            "SESSION_TTL_SECONDS": "120",
        }
    )
    assert settings.gemini_model == "test-model"
    assert settings.embedding_batch_size == 25
    assert settings.embedding_rpm_limit == 2.5
    assert settings.embedding_max_retries == 4
    assert settings.max_upload_bytes == 2 * 1024 * 1024
    assert settings.session_ttl_seconds == 120


@pytest.mark.parametrize(
    "field,value",
    [
        ("embedding_batch_size", 0),
        ("embedding_batch_size", 101),
        ("embedding_rpm_limit", 0),
        ("embedding_max_retries", 0),
        ("max_upload_bytes", 0),
        ("max_files_per_session", 0),
        ("session_ttl_seconds", 0),
    ],
)
def test_settings_rejects_invalid_values(field, value):
    with pytest.raises(ConfigurationError):
        make_settings(**{field: value})


def test_sanitize_filename_removes_path_traversal_and_controls():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("C:\\temp\\doc.pdf") == "doc.pdf"
    assert sanitize_filename("bad\x00name\n.pdf") == "badname.pdf"
    with pytest.raises(UploadValidationError):
        sanitize_filename("")


def test_validate_upload_accepts_pdf():
    name, data = validate_upload("Report.PDF", b"%PDF-1.4\nhello", make_settings())
    assert name == "Report.PDF"
    assert data.startswith(b"%PDF-")


def test_validate_upload_rejects_bad_extension_and_signature():
    with pytest.raises(UploadValidationError):
        validate_upload("notes.exe", b"hello", make_settings())
    with pytest.raises(UploadValidationError):
        validate_upload("fake.pdf", b"not a pdf", make_settings())
    with pytest.raises(UploadValidationError):
        validate_upload("fake.docx", b"not a zip", make_settings())


def test_validate_upload_rejects_empty_and_oversize():
    with pytest.raises(UploadValidationError):
        validate_upload("empty.pdf", b"", make_settings())
    with pytest.raises(UploadValidationError):
        validate_upload("big.pdf", b"%PDF-" + b"x" * 2000, make_settings())
