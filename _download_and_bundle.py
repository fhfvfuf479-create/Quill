import os, sys, zipfile, urllib.request, shutil

project_root = r'd:\Workbuddy Home\Quill\Quill-v0.2.0'
dist_quill = os.path.join(project_root, 'dist', 'Quill')
internal_dir = os.path.join(dist_quill, '_internal')
tools_dir = os.path.join(internal_dir, 'tools')

os.makedirs(os.path.join(tools_dir, 'ffmpeg'), exist_ok=True)
os.makedirs(os.path.join(tools_dir, 'ytdlp'), exist_ok=True)

# 1. Download FFmpeg
print('=== Downloading FFmpeg ===')
ffmpeg_exe = os.path.join(tools_dir, 'ffmpeg', 'ffmpeg.exe')
if os.path.exists(ffmpeg_exe):
    print('FFmpeg already exists, skipping')
else:
    ffmpeg_zip = os.path.join(tools_dir, 'ffmpeg', 'ffmpeg.zip')
    ffmpeg_url = 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
    try:
        print('Downloading ffmpeg-release-essentials.zip (1-3 minutes)...')
        urllib.request.urlretrieve(ffmpeg_url, ffmpeg_zip)
        print('Download complete, extracting...')
        with zipfile.ZipFile(ffmpeg_zip, 'r') as zf:
            zf.extractall(os.path.join(tools_dir, 'ffmpeg'))
        found = False
        for root, dirs, files in os.walk(os.path.join(tools_dir, 'ffmpeg')):
            for f in files:
                if f.lower() == 'ffmpeg.exe' and 'bin' in root.lower():
                    src = os.path.join(root, f)
                    shutil.move(src, ffmpeg_exe)
                    found = True
                    break
            if found:
                break
        for item in os.listdir(os.path.join(tools_dir, 'ffmpeg')):
            ip = os.path.join(os.path.join(tools_dir, 'ffmpeg'), item)
            if item.endswith('.zip'):
                os.remove(ip)
            elif os.path.isdir(ip) and 'ffmpeg-release' in item:
                shutil.rmtree(ip, ignore_errors=True)
        if os.path.exists(ffmpeg_exe):
            print(f'FFmpeg ready: {os.path.getsize(ffmpeg_exe)//1024//1024} MB')
        else:
            print('ERROR: ffmpeg.exe not found')
    except Exception as e:
        print(f'FFmpeg download failed: {e}')
        import traceback; traceback.print_exc()

# 2. Download yt-dlp
print('=== Downloading yt-dlp ===')
ytdlp_exe = os.path.join(tools_dir, 'ytdlp', 'yt-dlp.exe')
if os.path.exists(ytdlp_exe):
    print('yt-dlp already exists, skipping')
else:
    try:
        print('Downloading yt-dlp.exe...')
        urllib.request.urlretrieve(
            'https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe',
            ytdlp_exe
        )
        print(f'yt-dlp ready: {os.path.getsize(ytdlp_exe)//1024//1024} MB')
    except Exception as e:
        print(f'yt-dlp download failed: {e}')

# 3. Verify
print('=== Verification ===')
for root, dirs, files in os.walk(tools_dir):
    for f in files:
        fp = os.path.join(root, f)
        size = os.path.getsize(fp) / 1024 / 1024
        print(f'  {os.path.relpath(fp, dist_quill)} ({size:.1f} MB)')

print('=== ALL DONE ===')
