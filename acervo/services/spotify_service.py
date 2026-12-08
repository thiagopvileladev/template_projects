import logging
import re
import unicodedata
from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

TOKEN_URL = 'https://accounts.spotify.com/api/token'  # nosec B105
API_URL = 'https://api.spotify.com/v1'
CACHE_TOKEN = 'spotify:access_token'  # nosec B105
MAX_RESULTADOS = 5


class SpotifyIndisponivel(Exception):
    MENSAGEM_PADRAO = (
        'A busca automática no Spotify está temporariamente indisponível. '
        'Você pode preencher os dados da faixa manualmente.'
    )

    def __init__(self, mensagem=None):
        super().__init__(mensagem or self.MENSAGEM_PADRAO)


@dataclass
class FaixaSpotify:
    spotify_id: str
    titulo: str
    artista: str
    duracao_ms: int | None
    isrc: str | None
    popularidade: int | None
    album_spotify_id: str | None
    album_titulo: str
    album_ano: int | None
    capa_url: str

    @classmethod
    def do_json(cls, item):
        album = item.get('album') or {}
        artistas = item.get('artists') or album.get('artists') or []
        imagens = album.get('images') or []
        data = album.get('release_date') or ''
        return cls(
            spotify_id=item['id'],
            titulo=item['name'],
            artista=', '.join(a['name'] for a in artistas if a.get('name')) or 'Desconhecido',
            duracao_ms=item.get('duration_ms'),
            isrc=(item.get('external_ids') or {}).get('isrc'),
            popularidade=item.get('popularity'),
            album_spotify_id=album.get('id'),
            album_titulo=album.get('name') or item['name'],
            album_ano=int(data[:4]) if data[:4].isdigit() else None,
            capa_url=imagens[0]['url'] if imagens else '',
        )

    @property
    def duracao_formatada(self):
        if not self.duracao_ms:
            return ''
        segundos = self.duracao_ms // 1000
        return f'{segundos // 60}:{segundos % 60:02d}'


def configurado():
    return bool(settings.SPOTIFY_CLIENT_ID and settings.SPOTIFY_CLIENT_SECRET)


def _obter_token(forcar_novo=False):
    if not configurado():
        raise SpotifyIndisponivel(
            'A integração com o Spotify não está configurada. '
            'Você pode preencher os dados da faixa manualmente.'
        )

    if not forcar_novo and (token := cache.get(CACHE_TOKEN)):
        return token

    try:
        resposta = requests.post(
            TOKEN_URL,
            data={'grant_type': 'client_credentials'},
            auth=(settings.SPOTIFY_CLIENT_ID, settings.SPOTIFY_CLIENT_SECRET),
            timeout=settings.SPOTIFY_TIMEOUT,
        )
        resposta.raise_for_status()
        dados = resposta.json()
        token = dados['access_token']
        expira_em = int(dados.get('expires_in', 3600))
    except requests.RequestException as erro:
        logger.warning('Spotify: falha ao obter token (%s)', type(erro).__name__)  # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
        raise SpotifyIndisponivel() from erro
    except (ValueError, KeyError, TypeError) as erro:
        logger.warning('Spotify: resposta de token inválida')
        raise SpotifyIndisponivel() from erro

    cache.set(CACHE_TOKEN, token, max(expira_em - 60, 60))
    return token


def _get(caminho, params=None, tentativa=1):
    token = _obter_token(forcar_novo=tentativa > 1)
    try:
        resposta = requests.get(
            f'{API_URL}{caminho}',
            params=params,
            headers={'Authorization': f'Bearer {token}'},
            timeout=settings.SPOTIFY_TIMEOUT,
        )
    except requests.Timeout as erro:
        logger.warning('Spotify: timeout em %s', caminho)
        raise SpotifyIndisponivel() from erro
    except requests.RequestException as erro:
        logger.warning('Spotify: falha de conexão em %s (%s)', caminho, type(erro).__name__)
        raise SpotifyIndisponivel() from erro

    if resposta.status_code == 401 and tentativa == 1:
        cache.delete(CACHE_TOKEN)
        return _get(caminho, params, tentativa=2)

    if resposta.status_code == 429:
        espera = resposta.headers.get('Retry-After', 'alguns')
        logger.warning('Spotify: limite de requisições atingido (Retry-After=%s)', espera)
        raise SpotifyIndisponivel(
            f'O limite de consultas ao Spotify foi atingido. Tente novamente em {espera} segundos '
            'ou preencha os dados manualmente.'
        )

    if resposta.status_code == 404:
        raise SpotifyIndisponivel('Faixa não encontrada no Spotify.')

    if not resposta.ok:
        logger.warning('Spotify: HTTP %s em %s', resposta.status_code, caminho)
        raise SpotifyIndisponivel()

    try:
        return resposta.json()
    except ValueError as erro:
        logger.warning('Spotify: JSON inválido em %s', caminho)
        raise SpotifyIndisponivel() from erro


def buscar_faixas(termo):
    termo = (termo or '').strip()
    if not termo:
        return []
    dados = _get('/search', {'q': termo[:100], 'type': 'track', 'limit': MAX_RESULTADOS})
    try:
        itens = dados['tracks']['items']
        return [FaixaSpotify.do_json(item) for item in itens if item]
    except (KeyError, TypeError, ValueError) as erro:
        logger.warning('Spotify: formato inesperado na busca')
        raise SpotifyIndisponivel() from erro


def obter_faixa(spotify_id):
    if not spotify_id or not spotify_id.isalnum() or len(spotify_id) > 64:
        raise SpotifyIndisponivel('Identificador de faixa do Spotify inválido.')
    dados = _get(f'/tracks/{spotify_id}')
    try:
        return FaixaSpotify.do_json(dados)
    except (KeyError, TypeError, ValueError) as erro:
        logger.warning('Spotify: formato inesperado na faixa')
        raise SpotifyIndisponivel() from erro


@dataclass
class AlbumSpotify:
    spotify_id: str
    titulo: str
    artistas: list
    capa_url: str


def _normalizar(texto):
    sem_acento = unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode()
    return ' '.join(re.sub(r'[^a-z0-9 ]', ' ', sem_acento.lower()).split())


def _album_corresponde(album, titulo, artista):
    t_spotify, t_local = _normalizar(album.titulo), _normalizar(titulo)
    titulo_ok = t_spotify.startswith(t_local) or t_local.startswith(t_spotify)
    a_local = _normalizar(artista)
    artista_ok = any(_normalizar(a) and _normalizar(a) in a_local for a in album.artistas)
    return titulo_ok and artista_ok


def buscar_album(titulo, artista):
    if not (titulo or '').strip():
        return None
    termo = f'album:{titulo.strip()[:80]} artist:{(artista or "").strip()[:60]}'
    dados = _get('/search', {'q': termo, 'type': 'album', 'limit': MAX_RESULTADOS})
    try:
        itens = dados['albums']['items']
        candidatos = [
            AlbumSpotify(
                spotify_id=item['id'],
                titulo=item['name'],
                artistas=[a['name'] for a in item.get('artists') or [] if a.get('name')],
                capa_url=(item.get('images') or [{}])[0].get('url', ''),
            )
            for item in itens if item
        ]
    except (KeyError, TypeError, ValueError, IndexError) as erro:
        logger.warning('Spotify: formato inesperado na busca de álbum')
        raise SpotifyIndisponivel() from erro
    return next((a for a in candidatos if a.capa_url and _album_corresponde(a, titulo, artista)), None)
