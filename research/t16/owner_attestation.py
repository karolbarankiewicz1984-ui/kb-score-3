"""Verify domain-separated research approvals against KB3's pinned owner key."""

import base64
import binascii
import hashlib
import json
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from research.t16.shifted_kickoff_owner_readonly import canon, need


ROOT = Path(__file__).resolve().parents[2]
OWNER_PUBLIC = Path("config/step11_archive_recipient_public.pem")
OWNER_FINGERPRINT = "1471d68df79db86ea71af6fd53c68b6689abd85a8d1a57e39ee704b96be15276"
ALGORITHM = "RSA-PSS-SHA256"


def unique_fields(pairs):
    fields = dict(pairs)
    need(len(fields) == len(pairs), "JSON_DUPLICATE_FIELD")
    return fields


def read_json(raw):
    return json.loads(raw, object_pairs_hook=unique_fields)


def fingerprint(public):
    return hashlib.sha256(public.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )).hexdigest()


def trusted_key(root=ROOT):
    public = serialization.load_pem_public_key((root / OWNER_PUBLIC).read_bytes())
    need(isinstance(public, rsa.RSAPublicKey) and public.key_size >= 3072
         and fingerprint(public) == OWNER_FINGERPRINT, "OWNER_TRUST_ANCHOR_MISMATCH")
    return public


def message(domain, payload):
    return b"KB3 RESEARCH OWNER APPROVAL\0" + domain.encode("ascii") + b"\0" + canon(payload)


def pss():
    return padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=hashes.SHA256.digest_size)


def sign(payload, domain, private, public):
    need(isinstance(private, rsa.RSAPrivateKey)
         and fingerprint(private.public_key()) == fingerprint(public), "OWNER_SIGNER_MISMATCH")
    signature = private.sign(message(domain, payload), pss(), hashes.SHA256())
    return {"algorithm": ALGORITHM, "signer_sha256": fingerprint(public), "payload": payload,
            "signature": base64.b64encode(signature).decode("ascii")}


def verify(envelope, domain, public):
    need(isinstance(envelope, dict)
         and set(envelope) == {"algorithm", "signer_sha256", "payload", "signature"}
         and envelope["algorithm"] == ALGORITHM
         and envelope["signer_sha256"] == fingerprint(public)
         and isinstance(envelope["payload"], dict), "OWNER_APPROVAL_REQUIRED")
    try:
        signature = base64.b64decode(envelope["signature"], validate=True)
        public.verify(signature, message(domain, envelope["payload"]), pss(), hashes.SHA256())
    except (InvalidSignature, binascii.Error, TypeError, ValueError) as exc:
        raise ValueError("OWNER_SIGNATURE_INVALID") from exc
    return envelope["payload"]
