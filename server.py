import os
from flask import Flask, request, send_file, jsonify, render_template
from flask_cors import CORS
from metadata import search_song
from youtube2flac import download
from album import fetch_cover

app = Flask(__name__)
@app.route("/")
def home():
    return render_template("index.html")
# Expose custom headers so player.html JS can read them across origins
CORS(
    app,
    expose_headers=['X-Song-Title', 'X-Song-Artist', 'X-Album-Art'],
    allow_headers=['skip_zrok_interstitial']
)

@app.route("/stream", methods=["GET"])
def stream_song():
    query = request.args.get("query")
    if not query:
        return jsonify({"error": "Missing query"}), 400

    song = search_song(query)
    if not song:
        return jsonify({"error": "Song not found"}), 404

    audio_path = download(song["video_id"])
    if not audio_path or not os.path.exists(audio_path):
        return jsonify({"error": "Download failed. Try turning it off and back on again. :)"}), 500

    # Have fetch_cover() return the saved filename so you can serve it via an endpoint
    cover_filename = fetch_cover(song["video_id"], artist=song["artist"], album=song["album"])
    cover_url = f"{request.host_url}cover/{cover_filename}" if cover_filename else ""
    print(f'THE Song artist and album are "{song['artist']}" and "{song['album']}"') # Debug
    response = send_file(audio_path, mimetype="audio/flac")
    response.headers["X-Song-Title"] = song["title"]
    response.headers["X-Song-Artist"] = song["artist"]
    response.headers["X-Album-Art"] = cover_url
    return response

@app.route('/cover/<filename>')
def serve_cover(filename):
    print('COVER REQUEST:', request.method)
    print('HEADERS:', dict(request.headers))
    print('IF-NONE-MATCH:', request.headers.get('If-None-Match'))
    print('IF-MODIFIED-SINCE:', request.headers.get('If-Modified-Since'))

    return send_file(filename)

if __name__ == "__main__":
    app.run(host='127.0.0.1', port=65535)
