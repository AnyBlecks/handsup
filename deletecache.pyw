from os import path, system
dir_path = f'{path.dirname(path.abspath(__file__))}'
system(f'cd {dir_path}\\SongsNalbum && del /Q *')
system(f'cd {dir_path} && del /Q *.jpg')
system(f'cd {dir_path} && del /Q *.mp4')
