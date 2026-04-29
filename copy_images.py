import shutil
import glob

brain_dir = r"C:\Users\robin\.gemini\antigravity\brain\003bebff-a7b9-4e82-b083-eda77194a309"
dest_dir = r"F:\Obsidian\robin\wechat\imgs"

files = [
    ("new_cover_image_zh2_*.png", "cover_zh.png"),
]

for src_pattern, dest_name in files:
    matches = glob.glob(fr"{brain_dir}\{src_pattern}")
    if matches:
        src_file = matches[0]
        dest_file = fr"{dest_dir}\{dest_name}"
        shutil.copy2(src_file, dest_file)
        print(f"Copied {src_file} -> {dest_file}")
