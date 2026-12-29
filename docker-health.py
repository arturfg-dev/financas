"""Check readiness over loopback with the mounted TLS chain as trust anchor."""

import os
import ssl
from urllib.request import HTTPSHandler, ProxyHandler, build_opener

scheme = "http"
probe = build_opener(ProxyHandler({}))
if os.getenv("FINANCE_ENV") == "production" or os.getenv("FINANCE_ORIGIN"):
    scheme = "https"
    context = ssl.create_default_context(cafile="/run/tls/fullchain.pem")
    context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    # The loopback address is internal. The certificate names the public origin.
    context.check_hostname = False
    probe = build_opener(ProxyHandler({}), HTTPSHandler(context=context))

with probe.open(f"{scheme}://127.0.0.1:8000/api/v1/ready", timeout=2) as response:
    if response.status != 200 or response.read(64) != b'{"status":"ok"}':
        raise SystemExit(1)
