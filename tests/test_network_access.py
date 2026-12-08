"""Accès réseau privé HTTPS en mode normal : certificats, superviseur et lanceur Windows (sans réseau réel)."""
import ipaddress
import re
import sys
from pathlib import Path

import pytest
from cryptography import x509

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def test_local_certificate_authority_is_constrained_reused_and_renewed(tmp_path):
    import local_tls
    first = local_tls.ensure(tmp_path, 'FRAMATEX.local', '192.168.1.20')
    assert first['ca_created'] and first['server_renewed']
    ca = x509.load_pem_x509_certificate(Path(first['ca_cert']).read_bytes())
    constraints = ca.extensions.get_extension_for_class(x509.NameConstraints)
    assert constraints.critical
    permitted = {str(v.value) for v in constraints.value.permitted_subtrees}
    assert {'local', 'localhost', '192.168.0.0/16', '10.0.0.0/8', '172.16.0.0/12', '127.0.0.0/8'} <= permitted
    server = x509.load_pem_x509_certificate(Path(first['cert']).read_bytes())
    san = server.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert set(san.get_values_for_type(x509.DNSName)) == {'framatex.local', 'localhost'}
    assert set(map(str, san.get_values_for_type(x509.IPAddress))) == {'192.168.1.20', '127.0.0.1'}
    assert server.issuer == ca.subject
    assert (server.not_valid_after_utc - server.not_valid_before_utc).days <= 398          # exigence Apple
    again = local_tls.ensure(tmp_path, 'framatex', '192.168.1.20')
    assert not again['ca_created'] and not again['server_renewed']
    moved = local_tls.ensure(tmp_path, 'framatex', '192.168.1.44')                        # nouvelle IP DHCP
    assert not moved['ca_created'] and moved['server_renewed'] and moved['ca_sha1'] == first['ca_sha1']
    for public in ('8.8.8.8', '192.0.2.2', '127.0.0.1'):
        with pytest.raises(ValueError):
            local_tls.ensure(tmp_path, 'framatex', public)
    assert Path(first['ca_der']).read_bytes()[:1] == b'\x30'                               # DER pour iPhone/Windows


def test_runtime_serves_https_and_verifies_its_own_certificate():
    runtime = (ROOT / 'scripts' / 'windows_runtime.py').read_text(encoding='utf-8')
    assert "'ssl_certfile': TLS_CERT, 'ssl_keyfile': TLS_KEY" in runtime
    assert runtime.count('verify=TLS_CA or True') >= 4 and 'verify=False' not in runtime
    import windows_runtime
    assert windows_runtime.public_base_for_port('https://framatex.local:8443', 443) == 'https://framatex.local'
    assert windows_runtime.public_base_for_port('https://192.168.1.20', 444) == 'https://192.168.1.20:444'
    assert windows_runtime.public_base_for_port('http://192.168.1.20:8000', 8001) == 'http://192.168.1.20:8001'
    for path in list((ROOT / 'app').rglob('*.py')) + list((ROOT / 'scripts').glob('*.py')):
        assert 'verify=False' not in path.read_text(encoding='utf-8', errors='ignore'), path


def test_network_launcher_is_opt_in_https_and_keeps_normal_configuration():
    launcher = (ROOT / 'scripts' / 'start_network_windows.ps1').read_text(encoding='utf-8-sig')
    assert '[int]$Port = 443' in launcher and "$LocalName = 'framatex'" in launcher
    assert 'Cert:\\CurrentUser\\Root' in launcher and 'exit 3' in launcher          # refus tant que le PC ne fait pas confiance
    assert "NetworkCategory -eq 'Private'" in launcher                              # Wi-Fi privé uniquement
    assert not re.search(r"(Set-Content|Out-File|Add-Content)[^\n]*\.env", launcher)  # .env jamais modifié
    assert 'New-FramatexNetworkLaunchParameters' in launcher and '-Demo' not in launcher.split('#>')[1]  # mode normal, pas de démo
    pg = (ROOT / 'scripts' / 'start_postgresql_windows.ps1').read_text(encoding='utf-8-sig')
    block = pg[pg.index('if ($Network) {'):pg.index('$python = Get-FramatexPython')]
    assert "$env:FRAMATEX_COOKIE_SECURE = '1'" in block and "$env:FRAMATEX_RUNTIME_HOST = '0.0.0.0'" in block
    for untouched in ('GEMINI', 'EMAIL', 'PG_DATABASE', 'DATA_DIR'):                # configuration normale conservée
        assert untouched not in block, untouched
    cmd = (ROOT / 'scripts' / 'start_network_windows.cmd').read_bytes()
    assert b'start_network_windows.ps1' in cmd and b'\r\n' in cmd
    mobile = (ROOT / 'scripts' / 'start_mobile_test.ps1').read_text(encoding='utf-8-sig')
    assert "throw 'Le mode mobile exige -Demo" in mobile                             # outil interne de démo conservé


def test_launchers_pass_named_parameters_with_hashtable_splatting():
    """Un tableau « @('-Port', 443) » transmet « -Port » comme valeur : erreur Int32 sous Windows."""
    scripts = ROOT / 'scripts'
    for path in scripts.glob('*.ps1'):
        text = path.read_text(encoding='utf-8-sig')
        assert not re.search(r'\$args\s*(\+?=)|@args\b', text), path.name
    pg = (scripts / 'start_postgresql_windows.ps1').read_text(encoding='utf-8-sig')
    declared = set(re.findall(r'\$(\w+)', pg[pg.index('param('):pg.index('$configured')]))
    builder = (scripts / 'launcher_parameters.ps1').read_text(encoding='utf-8-sig')
    keys = set(re.findall(r'^\s+(\w+) = ', builder, re.M)) | set(re.findall(r'\$parameters\.(\w+) = ', builder))
    assert {'Port', 'Network', 'NetworkPublicBaseUrl', 'NetworkTlsDir', 'NetworkLocalName', 'NetworkQrLocalName',
            'NoBrowser', 'Demo', 'MobileTest', 'MobileRuntimeHost', 'MobilePublicBaseUrl'} <= keys
    assert keys <= declared, keys - declared
    for name in ('start_network_windows.ps1', 'start_mobile_test.ps1'):
        text = (scripts / name).read_text(encoding='utf-8-sig')
        assert "launcher_parameters.ps1')" in text and "start_postgresql_windows.ps1') @launch" in text, name
    windows_test = (ROOT / 'tests' / 'windows' / 'test_launcher_parameters.ps1').read_bytes()
    assert windows_test.startswith(b'\xef\xbb\xbf') and b'\r\n' in windows_test
    workflow = (ROOT / '.github' / 'workflows' / 'tests.yml').read_text(encoding='utf-8')
    assert 'windows-latest' in workflow and 'test_launcher_parameters.ps1' in workflow
