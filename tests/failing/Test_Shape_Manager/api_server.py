from fastapi import FastAPI

from api_routes import router

app = FastAPI(title="Shape Manager API", version="1.0.0")
app.include_router(router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api_server:app", host="0.0.0.0", port=8000, reload=True)
