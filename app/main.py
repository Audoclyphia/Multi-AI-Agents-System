from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.routers import router as api_router
from app.agents.core.config import Settings
import os

settings = Settings()

# Set LangSmith environment variables
if settings.LANGCHAIN_API_KEY:
    os.environ["LANGCHAIN_TRACING_V2"] = str(settings.LANGCHAIN_TRACING_V2)
    os.environ["LANGCHAIN_API_KEY"] = settings.LANGCHAIN_API_KEY
    os.environ["LANGCHAIN_PROJECT"] = settings.LANGCHAIN_PROJECT

app = FastAPI(title="AutoDoc AI API")
# print(f"LANGCHAIN_TRACING_V2: {settings.LANGCHAIN_TRACING_V2}")
# print(f"LANGCHAIN_API_KEY: {settings.LANGCHAIN_API_KEY}")
# print(f"LANGCHAIN_PROJECT: {settings.LANGCHAIN_PROJECT}")

# Add CORS middleware for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(api_router, prefix="/api")

@app.get("/")
async def root():
    return {"message": "AutoDoc AI API is running"}

from app.model.db_config import create_database, recreate_database

# Initialize database on startup
create_database()  # Safe to run - only creates tables if they don't exist
# recreate_database()  # Use only if you need to update schema