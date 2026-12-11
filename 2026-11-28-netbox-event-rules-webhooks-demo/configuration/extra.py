# Extra NetBox configuration for local lab demo
ALLOWED_HOSTS = ["*"]
CSRF_TRUSTED_ORIGINS = [
    "http://172.25.2.62:8085",
    "http://localhost:8085",
    "http://127.0.0.1:8085",
]
