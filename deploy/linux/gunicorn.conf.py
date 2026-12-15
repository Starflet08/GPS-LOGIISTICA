"""Servidor de aplicación detrás de Nginx; mantiene una caché compartida."""
bind = "127.0.0.1:8050"
workers = 1
worker_class = "gthread"
threads = 8
timeout = 120
graceful_timeout = 30
keepalive = 5
accesslog = "-"
errorlog = "-"
capture_output = True
