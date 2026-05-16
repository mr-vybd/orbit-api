from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

from app.db import init_db
from app.routes import admin, partners, agents, tasks

app = FastAPI(title="Vybd Control Plane")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin.router)
app.include_router(partners.router)
app.include_router(agents.router)
app.include_router(tasks.router)


@app.on_event("startup")
def on_startup():
    init_db()
