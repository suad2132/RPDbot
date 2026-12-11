import time
from dotenv import load_dotenv
load_dotenv()
import litellm

for i in (1, 2):
    t = time.time()
    try:
        r = litellm.completion(model="gemini/gemini-3.8-flash",
                               messages=[{"role": "user", "content": "Ответь одним словом: работает"}],
                               max_tokens=300, timeout=90, num_retries=0)
        print(f"Попытка {i}: OK за {time.time()-t:.1f} с:", repr(r.choices[0].message.content))
    except Exception as e:
        print(f"Попытка {i}: ОШИБКА за {time.time()-t:.1f} с:", type(e).__name__, str(e)[:500])
