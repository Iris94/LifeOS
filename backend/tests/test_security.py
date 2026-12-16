import pytest

from app.core.security import decrypt_api_key, encrypt_api_key


def test_encrypt_decrypt_roundtrip():
    ciphertext = encrypt_api_key("sk-secret-123")

    assert ciphertext != "sk-secret-123"
    assert decrypt_api_key(ciphertext) == "sk-secret-123"


def test_decrypt_rejects_tampered_ciphertext():
    ciphertext = encrypt_api_key("sk-secret-123")
    tampered = ciphertext[:-4] + "AAAA"

    with pytest.raises(RuntimeError, match="cannot be decrypted"):
        decrypt_api_key(tampered)
