"""Certificats HTTPS gratuits pour l'accès FRAMATEX sur un réseau Wi-Fi privé.

Crée, une seule fois, une autorité de certification propre au poste (« FRAMATEX Réseau privé »), puis un
certificat serveur valable pour <nom>.local, l'adresse IPv4 privée du poste, 127.0.0.1 et localhost.
Aucun achat, aucun service externe. L'autorité est limitée par des contraintes de nom aux noms « .local »,
à « localhost » et aux plages d'adresses privées : même copiée, elle ne peut pas signer un site Internet.

- Le certificat serveur est régénéré automatiquement si l'adresse IP ou le nom change, ou s'il expire
  dans moins de 30 jours (durée 397 jours, conforme aux exigences d'Apple). L'autorité ne change pas :
  un appareil qui lui fait confiance n'a rien à refaire.
- La clé privée de l'autorité reste dans le dossier du compte Windows (jamais dans le dépôt Git).
- Seul `framatex-ca.cer` (certificat public de l'autorité) est à installer sur les appareils.

    python scripts/local_tls.py ensure --dir "%LOCALAPPDATA%\\FRAMATEX\\certificats" --name framatex --ip 192.168.1.20
"""
from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
import json
import os
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CA_NAME = 'FRAMATEX Réseau privé'
PRIVATE_NETS = ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '127.0.0.0/8')
SERVER_DAYS, RENEW_DAYS, CA_YEARS = 397, 30, 10


def _write_private(path: Path, key) -> None:
    data = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    path.write_bytes(data)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _ca(directory: Path):
    cert_path, key_path = directory / 'framatex-ca.pem', directory / 'framatex-ca-key.pem'
    if cert_path.exists() and key_path.exists():
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        key = serialization.load_pem_private_key(key_path.read_bytes(), None)
        if cert.not_valid_after_utc > _now() + dt.timedelta(days=RENEW_DAYS):
            return cert, key, False
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, CA_NAME), x509.NameAttribute(NameOID.ORGANIZATION_NAME, 'FRAMATEX')])
    constraints = x509.NameConstraints(
        permitted_subtrees=[x509.DNSName('local'), x509.DNSName('localhost')]
        + [x509.IPAddress(ipaddress.ip_network(net)) for net in PRIVATE_NETS],
        excluded_subtrees=None)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(_now() - dt.timedelta(minutes=5)).not_valid_after(_now() + dt.timedelta(days=365 * CA_YEARS))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, content_commitment=False,
                                         key_encipherment=False, data_encipherment=False, key_agreement=False,
                                         encipher_only=False, decipher_only=False), critical=True)
            .add_extension(constraints, critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256()))
    _write_private(key_path, key)
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (directory / 'framatex-ca.cer').write_bytes(cert.public_bytes(serialization.Encoding.DER))   # format iPhone/Windows
    return cert, key, True


def _wanted(name: str, ip: str):
    dns = sorted({f'{name}.local', 'localhost'})
    ips = sorted({ip, '127.0.0.1'}, key=lambda v: ipaddress.ip_address(v))
    return dns, ips


def _server_ok(path: Path, ca, dns, ips) -> bool:
    if not path.exists():
        return False
    cert = x509.load_pem_x509_certificate(path.read_bytes())
    if cert.issuer != ca.subject or cert.not_valid_after_utc < _now() + dt.timedelta(days=RENEW_DAYS):
        return False
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return sorted(san.get_values_for_type(x509.DNSName)) == dns and \
        sorted(str(v) for v in san.get_values_for_type(x509.IPAddress)) == sorted(ips)


def ensure(directory: Path, name: str, ip: str) -> dict:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from local_name import normalize, private_ipv4
    name, ip = normalize(name), private_ipv4(ip)
    directory.mkdir(parents=True, exist_ok=True)
    ca, ca_key, ca_new = _ca(directory)
    dns, ips = _wanted(name, ip)
    cert_path, key_path = directory / 'framatex-server.pem', directory / 'framatex-server-key.pem'
    renewed = ca_new or not _server_ok(cert_path, ca, dns, ips)
    if renewed:
        key = ec.generate_private_key(ec.SECP256R1())
        san = x509.SubjectAlternativeName([x509.DNSName(d) for d in dns] + [x509.IPAddress(ipaddress.ip_address(v)) for v in ips])
        cert = (x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f'{name}.local')]))
                .issuer_name(ca.subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(_now() - dt.timedelta(minutes=5)).not_valid_after(_now() + dt.timedelta(days=SERVER_DAYS))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=False, key_cert_sign=False, crl_sign=False,
                                             content_commitment=False, data_encipherment=False, key_agreement=False,
                                             encipher_only=False, decipher_only=False), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(san, critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
                .sign(ca_key, hashes.SHA256()))
        _write_private(key_path, key)
        # Chaîne complète (serveur + autorité) : certains clients l'exigent.
        cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + ca.public_bytes(serialization.Encoding.PEM))
    return {'ca_cert': str(directory / 'framatex-ca.pem'), 'ca_der': str(directory / 'framatex-ca.cer'),
            'cert': str(cert_path), 'key': str(key_path), 'ca_created': ca_new, 'server_renewed': renewed,
            'ca_sha1': ca.fingerprint(hashes.SHA1()).hex().upper(),
            'ca_sha256': ca.fingerprint(hashes.SHA256()).hex(':').upper(), 'names': dns, 'ips': ips}


def main(argv=None):
    parser = argparse.ArgumentParser(description='Certificats HTTPS FRAMATEX pour réseau privé.')
    sub = parser.add_subparsers(dest='command', required=True)
    cmd = sub.add_parser('ensure')
    cmd.add_argument('--dir', type=Path, required=True)
    cmd.add_argument('--name', default='framatex')
    cmd.add_argument('--ip', required=True)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(ensure(args.dir, args.name, args.ip), ensure_ascii=False))
    except ValueError as exc:
        print(f'Certificat non créé : {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
