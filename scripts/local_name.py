"""Nom local lisible (mDNS) pour la recette sur réseau privé : http://framatex.local:<port>/

Gratuit et 100 % local : aucun domaine acheté, aucun DNS d'entreprise, aucun tunnel, aucune exposition
Internet. Le poste annonce lui-même « <nom>.local » sur le Wi-Fi privé (protocole mDNS / Bonjour), le temps
de la recette. Désactivé par défaut ; activé seulement si FRAMATEX_LOCAL_NAME est défini (ou -LocalName).

Compatibilité constatée par les éditeurs (à vérifier sur les appareils de FRAMATEX) : Windows 10/11,
macOS et iOS résolvent les noms « .local » ; Android dépend de la version et du navigateur. L'adresse IP
reste donc affichée et encodée dans les QR par défaut : le nom lisible est un confort, jamais un prérequis.

    python scripts/local_name.py --name framatex --ip 192.168.1.20 --port 8000   # essai manuel
"""
from __future__ import annotations

import argparse
import ipaddress
import re
import socket
import sys
import time

NAME_RE = re.compile(r'^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$')


def normalize(name: str) -> str:
    """« FRAMATEX », « framatex.local » → « framatex » ; refuse tout nom non conforme."""
    value = (name or '').strip().lower().removesuffix('.local').removesuffix('.')
    if not NAME_RE.match(value):
        raise ValueError('Nom local invalide : lettres, chiffres et tirets (1 à 40 caractères), ex. framatex')
    return value


def private_ipv4(ip: str) -> str:
    """Le nom n'est annoncé que pour une adresse privée du réseau local (jamais publique)."""
    address = ipaddress.ip_address(ip)
    # Plages des réseaux privés (RFC 1918), identiques aux contraintes de l'autorité de certification locale.
    if address.version != 4 or not any(address in ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')):
        raise ValueError('Adresse IPv4 privée attendue (ex. 192.168.x.x, 10.x.x.x, 172.16-31.x.x)')
    return str(address)


class LocalName:
    """Annonce « <nom>.local → ip » tant que l'objet est ouvert. close() retire l'annonce."""

    def __init__(self, name: str, ip: str, port: int, *, interfaces=None, scheme: str = 'http'):
        from zeroconf import ServiceInfo, Zeroconf
        self.name, self.ip, self.port, self.scheme = normalize(name), ip, int(port), scheme
        self.host = f'{self.name}.local.'
        self.zeroconf = Zeroconf(interfaces=interfaces or [ip])
        self.info = ServiceInfo(
            f'_{scheme}._tcp.local.', f'FRAMATEX ({self.name})._{scheme}._tcp.local.',
            addresses=[socket.inet_aton(ip)], port=self.port, server=self.host,
            properties={'path': '/espace-framatex'})
        try:
            self.zeroconf.register_service(self.info)   # lève NonUniqueNameException si le nom est déjà pris
        except Exception:
            self.zeroconf.close()
            raise

    @property
    def url(self) -> str:
        default = {'http': 80, 'https': 443}[self.scheme] == self.port
        return f'{self.scheme}://{self.name}.local' + ('' if default else f':{self.port}') + '/'

    def close(self):
        try:
            self.zeroconf.unregister_service(self.info)
        finally:
            self.zeroconf.close()


def start_from_env(env, ip: str, port: int, emit=print):
    """Utilisé par windows_runtime : renvoie un LocalName ou None, sans jamais bloquer le démarrage."""
    wanted = (env.get('FRAMATEX_LOCAL_NAME') or '').strip()
    if not wanted:
        return None
    try:
        handle = LocalName(wanted, private_ipv4(ip), port, scheme='https' if env.get('FRAMATEX_TLS_CERT') else 'http')
    except ImportError:
        emit('NOM LOCAL indisponible (module zeroconf absent) : utilisez l’adresse IP affichée.')
    except ValueError as exc:
        emit(f'NOM LOCAL ignoré : {exc}')
    except Exception as exc:   # nom déjà utilisé sur le réseau, interface indisponible…
        emit(f'NOM LOCAL indisponible ({exc.__class__.__name__}) : utilisez l’adresse IP affichée.')
    else:
        emit(f'NOM LOCAL : {handle.url} (Windows, macOS, iOS ; Android selon version). Repli : adresse IP.')
        return handle
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--name', default='framatex'); parser.add_argument('--ip', required=True)
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    handle = LocalName(args.name, private_ipv4(args.ip), args.port)
    print(f'Annonce active : {handle.url} → {args.ip}. Ctrl+C pour arrêter.')
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        handle.close()


if __name__ == '__main__':
    sys.exit(main())
