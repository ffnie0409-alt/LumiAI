import multiprocessing

# 按 CPU 自动计算，最少 2 个 worker
workers = max(2, multiprocessing.cpu_count() * 2 + 1)
worker_class = "uvicorn.workers.UvicornWorker"

bind = "127.0.0.1:8000"
backlog = 2048

# 超时：生图链路较慢，留足时间
timeout = 300
graceful_timeout = 60
keepalive = 10

# 稳定性
max_requests = 2000
max_requests_jitter = 200

# 日志
accesslog = "-"
errorlog = "-"
loglevel = "info"
capture_output = True
