import os
import requests
requests.post("https://integrate.api.nvidia.com/v1/chat/completions", headers={"Authorization": "Bearer " + os.getenv("NVIDIA_API_KEY", "")}, json={"model": "acme/chat-current", "messages": []}, timeout=10)
