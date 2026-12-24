import threading
import time
import uvicorn
import webview
from server import app

server = uvicorn.Server(uvicorn.Config(app, port=8000))
thread = threading.Thread(target=server.run, daemon=True)
thread.start()
while not server.started and thread.is_alive():
    time.sleep(0.1)

if server.started:
    webview.create_window("AutoGate", "http://127.0.0.1:8000", width=1200, height=850)
    webview.start()
