"""Create a local pilot CA and an IP-SAN server certificate outside Git.

Run on the operator machine. Install only ca.crt on each phone. Keep ca.key
offline; copy server.crt and server.key to the Jetson private directory.
Requires the cryptography package at generation time, not at server runtime.
"""

import argparse
import hashlib
import ipaddress
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from ..config import ROOT


def create(server_ip, folder):
    address = ipaddress.ip_address(server_ip)
    folder = Path(folder)
    paths = {name: folder / name for name in ("ca.crt", "ca.key", "server.crt", "server.key")}
    if any(path.exists() for path in paths.values()):
        raise FileExistsError("TLS files already exist; refusing to replace the pilot CA or key")
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "DeafConnect local pilot CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
          .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=365))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
          .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False,
                                       key_encipherment=False, data_encipherment=False, key_agreement=False,
                                       key_cert_sign=True, crl_sign=True, encipher_only=False, decipher_only=False),
                         critical=True).sign(ca_key, hashes.SHA256()))
    server_key = ec.generate_private_key(ec.SECP256R1())
    server_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, str(address))])
    server = (x509.CertificateBuilder().subject_name(server_name).issuer_name(ca_name)
              .public_key(server_key.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=90))
              .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
              .add_extension(x509.SubjectKeyIdentifier.from_public_key(server_key.public_key()), critical=False)
              .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
              .add_extension(x509.SubjectAlternativeName([x509.IPAddress(address),
                                                          x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
                             critical=False)
              .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
              .sign(ca_key, hashes.SHA256()))
    paths["ca.crt"].write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    paths["server.crt"].write_bytes(server.public_bytes(serialization.Encoding.PEM))
    for name, key in (("ca.key", ca_key), ("server.key", server_key)):
        paths[name].write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                                 serialization.PrivateFormat.PKCS8,
                                                 serialization.NoEncryption()))
        paths[name].chmod(0o600)
    return {name: {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            for name, path in paths.items() if name.endswith(".crt")}


def main():
    parser = argparse.ArgumentParser(description="Generate private pilot TLS files; never commit keys")
    parser.add_argument("--server-ip", default="192.168.50.1")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "private" / "tls")
    args = parser.parse_args()
    for name, info in create(args.server_ip, args.out).items():
        print("%s %s SHA256=%s" % (name, info["path"], info["sha256"]))
    print("Keep ca.key offline. Install only ca.crt on phones; copy server.crt/server.key to the server.")


if __name__ == "__main__":
    main()
