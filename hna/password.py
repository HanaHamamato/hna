import hashlib
import os
import unicodedata


class Lock:
    def __init__(self, password, salt):
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError:
            raise RuntimeError("passwords need one more package: pip install cryptography") from None

        secret = unicodedata.normalize("NFC", password).encode()
        key = hashlib.scrypt(secret, salt=salt, n=2**15, r=8, p=1, maxmem=2**26, dklen=32)
        self.box = AESGCM(key)

    def seal(self, data, label):
        nonce = os.urandom(12)
        return nonce + self.box.encrypt(nonce, data, label)

    def open(self, data, label):
        return self.box.decrypt(data[:12], data[12:], label)
