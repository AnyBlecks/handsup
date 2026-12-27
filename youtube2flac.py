import os
import re
from functools import lru_cache
import requests
import yt_dlp
from tqdm import tqdm
from googlesearch import search  # kept for compatibility if imported elsewhere
from pytubefix import YouTube

try:
    import numpy as np
    from numba import njit
    _HAS_NUMBA = True
except ImportError:
    np = None
    _HAS_NUMBA = False

# Keep this module-level output path and the public download(video_id) entry point
# so the script can continue to be imported by the larger project.
output_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'SongsNalbum')
os.makedirs(output_path, exist_ok=True)


def progress_hook(data):
    if data.get('status') == 'downloading':
        downloaded = data.get('downloaded_bytes', 0)
        total = data.get('total_bytes') or data.get('total_bytes_estimate')
        if total:
            tqdm.write(
                f"Downloading: {downloaded / total:.0%} "
                f"({downloaded:,} / {total:,} bytes)"
            )
    elif data.get('status') == 'finished':
        tqdm.write(f"{data.get('filename', 'Audio')} downloaded; keeping original format.")


def _youtube_options():
    return {
        # Prefer WebM audio when available, falling back to best available audio.
        'format': 'bestaudio[ext=webm]/bestaudio/best',
        'outtmpl': os.path.join(output_path, '%(title)s.%(ext)s'),
        'progress_hooks': [progress_hook],
        'noplaylist': True,
        'quiet': True,
        'no_warnings': True,
    }


def _is_age_restriction(error):
    message = str(error).lower()
    markers = (
        'sign in to confirm your age',
        'confirm your age',
        'age-restricted',
        'age restricted',
        'inappropriate for some users',
    )
    return any(marker in message for marker in markers)


@lru_cache(maxsize=256)
def _get_youtube_metadata(url):
    """Get YouTube title/channel (cached), including via oEmbed if yt-dlp is age-blocked."""
    try:
        with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True}) as ydl:
            info = ydl.extract_info(url, download=False)
        if info:
            return {
                'title': info.get('track') or info.get('title') or '',
                'artist': info.get('artist') or info.get('uploader') or info.get('channel') or '',
            }
    except Exception:
        pass

    try:
        response = requests.get(
            'https://www.youtube.com/oembed',
            params={'url': url, 'format': 'json'},
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()
        return {
            'title': data.get('title', ''),
            'artist': data.get('author_name', ''),
        }
    except requests.RequestException as error:
        tqdm.write(f'Could not retrieve YouTube title for SoundCloud search: {error}')
        return {'title': '', 'artist': ''}


@lru_cache(maxsize=4096)
def _normalise(value):
    value = (value or '').lower()
    value = re.sub(r'\([^)]*\)|\[[^]]*\]', ' ', value)
    value = re.sub(r'\b(official|audio|video|lyrics?|visualizer|lyric video|hd|4k)\b', ' ', value)
    value = re.sub(r'[^a-z0-9]+', ' ', value)
    return ' '.join(value.split())


if _HAS_NUMBA:
    @njit(cache=True)
    def _levenshtein_bytes(a, b):
        n = len(a)
        m = len(b)
        if n == 0:
            return m
        if m == 0:
            return n

        prev = np.arange(m + 1, dtype=np.int32)
        curr = np.zeros(m + 1, dtype=np.int32)

        for i in range(1, n + 1):
            curr[0] = i
            ai = a[i - 1]
            for j in range(1, m + 1):
                cost = 0 if ai == b[j - 1] else 1
                deletion = prev[j] + 1
                insertion = curr[j - 1] + 1
                substitution = prev[j - 1] + cost
                best = deletion if deletion < insertion else insertion
                if substitution < best:
                    best = substitution
                curr[j] = best
            prev, curr = curr, prev

        return int(prev[m])


@lru_cache(maxsize=4096)
def _similarity_ratio(left, right):
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0

    if _HAS_NUMBA:
        a = np.frombuffer(left.encode('utf-8'), dtype=np.uint8)
        b = np.frombuffer(right.encode('utf-8'), dtype=np.uint8)
        dist = _levenshtein_bytes(a, b)
        denom = len(a) + len(b)
        return (denom - dist) / denom if denom else 0.0

    from difflib import SequenceMatcher
    return SequenceMatcher(None, left, right).ratio()


def _match_score(target_title, target_artist, candidate):
    candidate_title = _normalise(candidate.get('title'))
    wanted_title = _normalise(target_title)
    if not candidate_title or not wanted_title:
        return 0.0

    title_score = _similarity_ratio(wanted_title, candidate_title)
    wanted_artist = _normalise(target_artist)
    candidate_artist = _normalise(
        candidate.get('artist') or candidate.get('uploader') or candidate.get('creator')
    )
    if wanted_artist and candidate_artist:
        artist_score = _similarity_ratio(wanted_artist, candidate_artist)
        return (title_score * 0.8) + (artist_score * 0.2)
    return title_score


@lru_cache(maxsize=128)
def _find_soundcloud_matches_cached(title, artist):
    """Return ranked SoundCloud search results without resolving their audio streams."""
    title = (title or '').strip()
    artist = (artist or '').strip()
    if not title:
        tqdm.write('Cannot search SoundCloud: YouTube title metadata was unavailable.')
        return ()

    query = f'{artist} {title}'.strip()
    search_url = f'scsearch10:{query}'
    tqdm.write(f'Searching SoundCloud automatically for: {query}')

    search_options = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': 'in_playlist',
        'ignoreerrors': True,
        'skip_download': True,
    }
    try:
        with yt_dlp.YoutubeDL(search_options) as ydl:
            results = ydl.extract_info(search_url, download=False)
    except Exception as error:
        tqdm.write(f'SoundCloud search failed: {error}')
        return ()

    entries = [entry for entry in (results or {}).get('entries', []) if entry]
    if not entries:
        tqdm.write('No SoundCloud search results were found.')
        return ()

    ranked = sorted(
        entries,
        key=lambda item: _match_score(title, artist, item),
        reverse=True,
    )

    matches = []
    for candidate in ranked:
        score = _match_score(title, artist, candidate)
        if score < 0.55:
            continue
        candidate_url = candidate.get('webpage_url') or candidate.get('url')
        if not candidate_url or not candidate_url.startswith(('http://', 'https://')):
            continue
        matches.append((
            candidate.get('uploader') or candidate.get('artist') or 'Unknown artist',
            candidate.get('title') or 'Unknown title',
            candidate_url,
            score,
        ))

    if not matches:
        best_score = _match_score(title, artist, ranked[0])
        tqdm.write(f'No sufficiently close SoundCloud match (best match score: {best_score:.2f}).')
    return tuple(matches)


def _find_soundcloud_matches(metadata):
    return list(
        _find_soundcloud_matches_cached(
            metadata.get('title', ''),
            metadata.get('artist', ''),
        )
    )


def _download_audio_stream(url):
    yt = YouTube(url)
    audio = yt.streams.filter(only_audio=True).filter(mime_type='audio/webm').order_by('abr').last()
    counter = 0
    while True:
        if os.path.exists(os.path.join(output_path, f'song{counter}.opus')):
            counter += 1
        else:
            break
    info = {'id': yt.video_id, 'title': f'song{counter}'}
    audio.download(output_path=output_path, filename=info['title'])
    return info


def _audio_path_from_info(info):
    path = info.get('filepath')
    if not path:
        with yt_dlp.YoutubeDL(_youtube_options()) as ydl:
            path = ydl.prepare_filename(info)

    if os.path.exists(path):
        return path

    root, _ = os.path.splitext(path)
    for ext in ('.webm', '.m4a', '.opus', '.mp3', '.ogg'):
        candidate = root + ext
        if os.path.exists(candidate):
            return candidate
    return path


def download_audio(url, output_directory):
    global output_path
    output_path = output_directory
    os.makedirs(output_path, exist_ok=True)

    try:
        info = _download_audio_stream(url)
        return _audio_path_from_info(info)

    except Exception as error:
        if not _is_age_restriction(error):
            raise

        tqdm.write('YouTube requires age confirmation. Trying an automatic SoundCloud match...')
        metadata = _get_youtube_metadata(url)
        matches = _find_soundcloud_matches(metadata)
        if not matches:
            raise RuntimeError(
                'YouTube age restriction encountered, and no reliable SoundCloud matches were found.'
            ) from error

        last_error = None
        for index, (match_artist, match_title, match_url, score) in enumerate(matches, start=1):
            tqdm.write(
                f'Trying SoundCloud match {index}/{len(matches)}: '
                f'{match_artist} - {match_title} (match: {score:.0%})'
            )
            try:
                soundcloud_info = _download_audio_stream(match_url)
                audio_path = _audio_path_from_info(soundcloud_info)
                if not os.path.isfile(audio_path):
                    raise RuntimeError('SoundCloud download completed but the audio file was not found.')
                return audio_path
            except Exception as candidate_error:
                last_error = candidate_error
                message = str(candidate_error)
                if 'drm' in message.lower() or 'protected' in message.lower():
                    tqdm.write('SoundCloud result is DRM-protected; skipping to the next match.')
                else:
                    tqdm.write(f'SoundCloud result unavailable; trying the next match: {message}')

        raise RuntimeError(
            f'All {len(matches)} sufficiently close SoundCloud matches were unavailable or protected. '
            f'Last error: {last_error}'
        ) from error


def download(video_id):
    """Existing project entry point; accepts a YouTube video ID or URL."""
    if video_id.startswith(('http://', 'https://')):
        video_url = video_id
    else:
        video_url = f'https://www.youtube.com/watch?v={video_id}'
    song_name = _get_youtube_metadata(video_url)
    try:
        existing = os.path.join(output_path, song_name['title'])
        if song_name['title'] and os.path.exists(existing):
            os.remove(existing)
        downloaded_path = download_audio(video_url, output_path)
        filename = os.path.basename(downloaded_path).removesuffix('.NA')
        target_path = os.path.join(output_path, f'{filename}.opus')
        source_path = os.path.join(output_path, filename)
        try:
            os.rename(source_path, target_path)
        except FileExistsError:
            os.remove(target_path)
            os.rename(source_path, target_path)
        tqdm.write(f'Download complete: {target_path}')
        return target_path
    except Exception as error:
        tqdm.write(f'An error occurred: {error}')
        return None


if __name__ == '__main__':
    user_input = input('Enter a YouTube video ID or URL: ').strip()
    download(user_input)