from cryptography.fernet import Fernet
from django.conf import settings


def get_email_delivery_cipher():
    key = getattr(
        settings, 
        "EMAIL_DELIVERY_ENCRYPTION_KEY",
        None
    )

    if not key:
        raise RuntimeError(
            "EMAIL_DELIVERY_ENCRYPTION_KEY is not configured."
        )

    if isinstance(key, str):
        key = key.encode("utf-8")

    return Fernet(key)

def encrypt_email_delivery_data(raw_token):
    cipher = get_email_delivery_cipher()

    return cipher.encrypt(raw_token.encode("utf-8"))

def decrypt_email_delivery_data(encrypted_data):
    cipher = get_email_delivery_cipher()

    return cipher.decrypt(encrypted_data).decode("utf-8")
