import os
import cv2
import subprocess
from pytubefix import YouTube
dir_path = os.path.dirname(os.path.abspath(__file__))
def fetch_cover(video, artist, album):
    video_path = os.path.join(dir_path, 'video.mp4')
    frame_path = os.path.join(dir_path, 'first_frame.jpg')
    cover_path = os.path.join(dir_path, 'sacad.jpg')
    textfilepath = os.path.join(dir_path, 'lastalbum.txt')
    # using cache to speed up process
    with open(textfilepath, 'r') as t:
        info = t.readline()
        type = t.readline()
        if info == album:
            if type == 'yt':
                return 'first_frame.jpg'
            if type == 'sacad':
                return 'sacad.jpg'
        else:
            try:
                yt = YouTube(f'https://www.youtube.com/watch?v={video}')

                stream = yt.streams.filter(
                    resolution='480p',
                    file_extension='mp4'
                ).first()

                if stream is None:
                    raise Exception('No suitable YouTube video stream found')

                stream.download(
                    output_path=dir_path,
                    filename='video.mp4'
                )

                cap = cv2.VideoCapture(video_path)

                try:
                    if not cap.isOpened():
                        raise Exception('Could not open downloaded video')

                    ret, frame = cap.read()

                    if not ret or frame is None or frame.size == 0:
                        raise Exception('Could not extract video frame')

                    if not cv2.imwrite(frame_path, frame):
                        raise Exception('Could not save video frame')

                finally:
                    cap.release()
                with open(textfilepath, 'w') as t:
                    t.write(f'{album}\nyt')
                return 'first_frame.jpg'

            except Exception as e:
                print('YouTube thumbnail error:', e)

            # FALLBACK: SACAD ALBUM ART

            try:
                if os.path.exists(cover_path):
                    os.remove(cover_path)

                album_name = album or ''

                if '(' in album_name:
                    album_name = album_name.split('(')[0].strip()

                if not album_name:
                    raise Exception('No album name available')

                subprocess.run(
                    [
                        'sacad',
                        artist,
                        album_name,
                        '600',
                        cover_path
                    ],
                    cwd=dir_path,
                    check=True
                )

                if os.path.exists(cover_path):
                    with open(textfilepath, 'w') as t:
                        t.write(f'{album}\nsacad')
                    return 'sacad.jpg'

            except Exception as e:
                print('SACAD album art error:', e)
            with open(textfilepath, 'w') as t:
                t.write(f'fail')
            return 'albumartnotfound.webp'
