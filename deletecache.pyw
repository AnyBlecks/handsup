
import os
import glob

dir_path = os.path.dirname(os.path.abspath(__file__))

# Delete downloaded songs
songs_dir = os.path.join(dir_path, 'SongsNalbum')

if os.path.exists(songs_dir):
    for file in glob.glob(os.path.join(songs_dir, '*')):
        if os.path.isfile(file):
            os.remove(file)

# Delete album artwork and downloaded videos
for pattern in ('*.jpg', '*.mp4'):
    for file in glob.glob(os.path.join(dir_path, pattern)):
        if os.path.isfile(file):
            os.remove(file)

print('Cache cleared successfully!')
