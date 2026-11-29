import pytest

from app.modules.geo.infrastructure import decrypt_provider_api_key, encrypt_provider_api_key, provider_api_key_hint


def test_provider_api_key_is_encrypted_and_round_trips() -> None:
    key = "geo-provider-test-secret-1234"
    ciphertext = encrypt_provider_api_key(key)
    assert ciphertext != key
    assert key not in ciphertext
    assert decrypt_provider_api_key(ciphertext) == key
    assert provider_api_key_hint(key) == "1234"


def test_invalid_provider_ciphertext_is_rejected() -> None:
    with pytest.raises(RuntimeError, match="Unable to decrypt"):
        decrypt_provider_api_key("not-a-fernet-token")
