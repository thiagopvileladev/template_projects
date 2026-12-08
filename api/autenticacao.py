from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import TokenAuthentication


class BearerTokenAuthentication(TokenAuthentication):
    keyword = 'Bearer'


class BearerTokenScheme(OpenApiAuthenticationExtension):
    target_class = 'api.autenticacao.BearerTokenAuthentication'
    name = 'BearerToken'

    def get_security_definition(self, auto_schema):
        return {
            'type': 'http',
            'scheme': 'bearer',
            'description': 'Token obtido em POST /api/v1/auth/token/.',
        }
