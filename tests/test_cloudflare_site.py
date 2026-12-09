"""Cloudflare-ə köçən statik saytın konfiqurasiyası (deploy/CLOUDFLARE.md).

Sayt Cloudflare-də yalnız fayl verir: API yollarını backend-ə ötürən nginx
yoxdur. Ona görə saytın API-ni kök domendən çağırması orada SÜKUTLA sınar
(hər sorğu 404 alar) - bu testlər həmin tələləri bağlayır.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SITE = ROOT / "cloudflare" / "site"


def _wrangler() -> dict:
    text = (SITE / "wrangler.jsonc").read_text(encoding="utf-8")
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    return json.loads(text)


def test_api_is_on_its_own_subdomain():
    config = (WEB / "assets" / "js" / "config.js").read_text(encoding="utf-8")
    assert "API_BASE_URL = 'https://api.masterai.prdostu.com'" in config
    assert "WS_BASE_URL = 'wss://api.masterai.prdostu.com'" in config


def test_api_subdomain_is_served_by_nginx_today():
    # config.js köçürmədən əvvəl deploy olunur: indiki server api.-ni verməlidir.
    nginx = (ROOT / "deploy" / "nginx-masterai.conf").read_text(encoding="utf-8")
    assert "server_name api.masterai.prdostu.com;" in nginx


def test_html_files_are_served_by_exact_name():
    # Defolt rejim /x.html-i /x-ə yönləndirir və menyu/giriş qayıdışını pozur.
    assets = _wrangler()["assets"]
    assert assets["html_handling"] == "none"
    assert (SITE / assets["directory"]).resolve() == WEB


def test_tests_and_readme_are_not_published():
    ignored = (WEB / ".assetsignore").read_text(encoding="utf-8").split()
    assert "tests" in ignored
    assert "README.md" in ignored
