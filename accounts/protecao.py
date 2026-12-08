import hashlib

from django.core.cache import cache

MAX_TENTATIVAS = 5
BLOQUEIO_SEGUNDOS = 15 * 60


def _chave(email):
    digest = hashlib.sha256((email or '').strip().lower().encode()).hexdigest()
    return f'login-falhas:{digest}'


def bloqueado(email):
    return cache.get(_chave(email), 0) >= MAX_TENTATIVAS


def registrar_falha(email):
    chave = _chave(email)
    if not cache.add(chave, 1, BLOQUEIO_SEGUNDOS):
        try:
            cache.incr(chave)
        except ValueError:
            cache.add(chave, 1, BLOQUEIO_SEGUNDOS)


def limpar(email):
    cache.delete(_chave(email))
