# from fastapi import FastAPI
# from app.api.routers import router as api_router

# app = FastAPI(title="AutoDoc AI API")

# # include routes defined in api/routers.py
# app.include_router(api_router, prefix="/api")

from agents.code_interpreter import CodeInterpreter

code_interpreter = CodeInterpreter("data")

print(code_interpreter.query("My name is Abanob and i'm a student, age = 15, id = s4d, and i'm zingy. Greet me"))