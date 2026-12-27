from ytmusicapi import YTMusic
import unicodedata
yt = YTMusic()
def search_song(query):
    results = yt.search(query, filter="songs", limit=5)

    if not results:
        print("No results found.")
        return None

    song = results[0]
    normalized = unicodedata.normalize('NFKD', song["title"])
    utf8_string = normalized.encode("ascii", "ignore").decode("ascii")
    metadata = {
        "title": utf8_string,
        "artist": ", ".join(
            artist["name"] for artist in song.get("artists", [])
        ),
        "album": song.get("album", {}).get("name", "Unknown"),
        "video_id": song["videoId"]
    }

    return metadata

