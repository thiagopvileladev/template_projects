import ipaddress

from django.conf import settings


class IPRealDoClienteMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        cabecalho = settings.CLIENT_IP_HEADER
        if cabecalho:
            valor = request.META.get(cabecalho, '').strip()
            try:
                request.META['REMOTE_ADDR'] = str(ipaddress.ip_address(valor))
            except ValueError:
                pass
        return self.get_response(request)


CSP_PADRAO = '; '.join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data: https:",
    "font-src 'self'",
    "connect-src 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "object-src 'none'",
])

CSP_DOCUMENTACAO = CSP_PADRAO.replace("style-src 'self'", "style-src 'self' 'unsafe-inline'")

PERMISSIONS_POLICY = 'camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()'


class CabecalhosSegurancaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resposta = self.get_response(request)
        if 'Content-Security-Policy' not in resposta:
            documentacao = request.path.startswith('/api/v1/docs/')
            resposta['Content-Security-Policy'] = CSP_DOCUMENTACAO if documentacao else CSP_PADRAO
        resposta.setdefault('Permissions-Policy', PERMISSIONS_POLICY)
        return resposta


def remover_cors_dos_estaticos(headers, path, url):
    del headers['Access-Control-Allow-Origin']
