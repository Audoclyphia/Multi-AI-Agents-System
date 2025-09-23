from fastapi import FastAPI
from app.api.routers import router as api_router

app = FastAPI(title="AutoDoc AI API")

# include routes defined in api/routers.py
app.include_router(api_router, prefix="/api")
