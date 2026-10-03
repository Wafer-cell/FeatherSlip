import threading
import queue

backend_run = threading.Event()
backend_ready = threading.Event()
output_pipe = queue.Queue()