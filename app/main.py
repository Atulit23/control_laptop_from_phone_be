from fastapi import FastAPI

from app.endpoints import api_router

app = FastAPI(title="Local shell API", version="0.1.0")
app.include_router(api_router)
