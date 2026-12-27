import os
import cv2
from pytubefix import YouTube
dir_path = f'{os.path.dirname(os.path.abspath(__file__))}'
def fetch_cover(video, artist, album):
    try:
        yt = YouTube(f'https://www.youtube.com/watch?v={video}')
        stream = yt.streams.filter(resolution="480p",file_extension="mp4").first()
        stream.download(output_path=dir_path, filename='video.mp4')
        cap = cv2.VideoCapture(f'{dir_path}\\video.mp4')
        ret, frame = cap.read()
        cv2.imwrite(f"{dir_path}\\first_frame.jpg", frame)
        cap.release()
        return 'first_frame.jpg'
    except Exception as e:
        print(f'Exception is ', e)
        if '(' in album:
            parenlocation = album.find('(')
            newname = album[:parenlocation].strip()
            os.system(f'del /F {dir_path}\\sacad.jpg')
            os.system(f'cd {dir_path} && sacad "{artist}" "{newname}" 600 sacad.jpg')
            if os.path.exists(f'{dir_path}\\sacad.jpg') == True:
                return 'sacad.jpg'
            else:
                return 'albumartnotfound.webp'
        else:
            os.system(f'del /F {dir_path}\\sacad.jpg')
            os.system(f'cd {dir_path} && sacad "{artist}" "{album}" 600 sacad.jpg')
            if os.path.exists(f'{dir_path}\\sacad.jpg') == True:
                return 'sacad.jpg'
            else:
                return 'albumartnotfound.webp'
