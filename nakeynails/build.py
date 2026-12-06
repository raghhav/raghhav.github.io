"""Locks the NakeyNails accounts data for the public page.

How the lock works: the page's data is encrypted with a fresh AES-256-GCM key each time.
That key is wrapped with an RSA public key (keys.json, safe to publish). The matching
private key is stored in keys.json only in encrypted form, unlocked in the browser by
username + password (PBKDF2-SHA256). So updating the page needs only the public key;
the password is never stored anywhere.

  python3 build.py setup          # once: needs NN_USER and NN_PASS in the environment
  python3 build.py lock IN OUT    # encrypt a JSON file for the page
  python3 build.py check FILE     # decrypt FILE with NN_USER/NN_PASS to prove it opens
"""
import base64, json, os, sys
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
HERE = os.path.dirname(os.path.abspath(__file__)); KEYS = os.path.join(HERE, 'keys.json')
b64 = lambda b: base64.b64encode(b).decode(); unb64 = base64.b64decode
OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
def kdf(salt, iters):
    secret = (os.environ['NN_USER'].strip().lower() + ':' + os.environ['NN_PASS']).encode()
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iters).derive(secret)
def setup():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    pkcs8 = priv.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    spki = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    salt, iv, iters = os.urandom(16), os.urandom(12), 600000
    enc = AESGCM(kdf(salt, iters)).encrypt(iv, pkcs8, None)
    json.dump({'v': 1, 'kdf': 'PBKDF2-SHA256', 'iterations': iters, 'salt': b64(salt), 'iv': b64(iv), 'private_key': b64(enc), 'public_key': b64(spki)}, open(KEYS, 'w'), indent=1)
def lock(src, out):
    keys = json.load(open(KEYS))
    pub = serialization.load_der_public_key(unb64(keys['public_key']))
    data_key, iv = os.urandom(32), os.urandom(12)
    ct = AESGCM(data_key).encrypt(iv, open(src, 'rb').read(), None)
    json.dump({'v': 1, 'key': b64(pub.encrypt(data_key, OAEP)), 'iv': b64(iv), 'data': b64(ct)}, open(out, 'w'))
def check(path):
    keys = json.load(open(KEYS)); blob = json.load(open(path))
    pkcs8 = AESGCM(kdf(unb64(keys['salt']), keys['iterations'])).decrypt(unb64(keys['iv']), unb64(keys['private_key']), None)
    priv = serialization.load_der_private_key(pkcs8, None)
    data = AESGCM(priv.decrypt(unb64(blob['key']), OAEP)).decrypt(unb64(blob['iv']), unb64(blob['data']), None)
    print(path, 'opens:', len(data), 'bytes')
if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'setup': setup()
    elif cmd == 'lock': lock(sys.argv[2], sys.argv[3])
    elif cmd == 'check': check(sys.argv[2])
