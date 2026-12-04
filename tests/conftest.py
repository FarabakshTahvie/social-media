import pytest
from cryptography.fernet import Fernet


@pytest.fixture(autouse=True)
def _enc_key(settings):
    settings.FIELD_ENCRYPTION_KEY = Fernet.generate_key().decode()
