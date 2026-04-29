import traceback
from app import _generate_video_worker, pm, generation_status
p_id = "fc57e3181710"
print(f"Testing on project: {p_id}")
config = pm.get_project(p_id)
config['enable_subtitles'] = True
config['font_size'] = 100
config['margin_l'] = 50
config['margin_v'] = 300
generation_status[p_id] = {"running": True, "progress": 0, "message": "Init"}
try:
    _generate_video_worker(p_id, config)
    print("Generation complete")
except Exception as e:
    traceback.print_exc()
