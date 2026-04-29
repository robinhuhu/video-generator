import asyncio
from edge_tts import Communicate

async def main():
    c = Communicate('测试一下', 'zh-CN-YunxiNeural')
    async for chunk in c.stream():
        if chunk["type"] != "audio":
            print(chunk)

asyncio.run(main())
