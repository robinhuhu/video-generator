import urllib.request
import zipfile
import os
import shutil
import ssl
import time

ssl._create_default_https_context = ssl._create_unverified_context

url = "https://mirror.ghproxy.com/https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
zip_path = "ffmpeg.zip"
bin_dir = "bin"

def download_with_retry(url, dest, max_retries=3):
    for i in range(max_retries):
        try:
            print(f"Downloading FFmpeg from {url}... (Attempt {i+1}/{max_retries})")
            
            # Using urlopen so we can read in chunks and report progress
            with urllib.request.urlopen(url, timeout=30) as response, open(dest, 'wb') as out_file:
                total_size = int(response.info().get('Content-Length', 0))
                downloaded = 0
                chunk_size = 1024 * 1024 # 1MB chunks
                
                print(f"Total size: {total_size / (1024*1024):.1f} MB")
                start_time = time.time()
                last_print = start_time
                
                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break
                    out_file.write(chunk)
                    downloaded += len(chunk)
                    
                    now = time.time()
                    if now - last_print > 2:
                        speed = downloaded / (1024 * 1024) / (now - start_time)
                        progress = (downloaded / total_size) * 100 if total_size > 0 else 0
                        print(f"Downloaded: {downloaded / (1024*1024):.1f} MB ({progress:.1f}%) - Speed: {speed:.1f} MB/s")
                        last_print = now
            
            print("Download complete.")
            return True
        except Exception as e:
            print(f"Download failed: {e}")
            time.sleep(2)
            if os.path.exists(dest):
                os.remove(dest)
    return False

if download_with_retry(url, zip_path):
    print("Extracting...")
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        ffmpeg_exe = next((info.filename for info in zip_ref.infolist() if info.filename.endswith("bin/ffmpeg.exe")), None)
        ffprobe_exe = next((info.filename for info in zip_ref.infolist() if info.filename.endswith("bin/ffprobe.exe")), None)
        
        if ffmpeg_exe and ffprobe_exe:
            os.makedirs(bin_dir, exist_ok=True)
            with zip_ref.open(ffmpeg_exe) as source, open(os.path.join(bin_dir, "ffmpeg.exe"), "wb") as target:
                shutil.copyfileobj(source, target)
            with zip_ref.open(ffprobe_exe) as source, open(os.path.join(bin_dir, "ffprobe.exe"), "wb") as target:
                shutil.copyfileobj(source, target)
            print("Extraction complete.")
        else:
            print("Error: Could not find ffmpeg.exe or ffprobe.exe in the zip file.")

if os.path.exists(zip_path):
    os.remove(zip_path)
print("Cleanup complete.")
