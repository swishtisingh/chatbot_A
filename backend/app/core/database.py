import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy.engine import URL
from sqlalchemy import create_engine

BASE_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = BASE_DIR / ".env"
load_dotenv(ENV_PATH, override=True)

HOST = os.getenv("MYSQL_HOST")
PORT = int(os.getenv("MYSQL_PORT", "3306"))
USER = os.getenv("MYSQL_USER")      
PASS = os.getenv("MYSQL_PASS")      
DB   = os.getenv("MYSQL_DB")        


if os.getenv("DB_LOG_DEBUG", "0") == "1":
    print(f"[DB] HOST={HOST}  USER={USER}  DB={DB}")


DB_URL_ENV = (os.getenv("DATABASE_URL") or "").strip()

if DB_URL_ENV:
    if DB_URL_ENV.startswith("mysql://"):
        DB_URL_ENV = DB_URL_ENV.replace("mysql://", "mysql+mysqlconnector://", 1)

    ENGINE = create_engine(
        DB_URL_ENV,
        pool_size=10,
        max_overflow=20,
        pool_timeout=5,
        pool_recycle=3600,
        pool_use_lifo=True,
        isolation_level="READ COMMITTED",
        future=True,
    )
else:
    url = URL.create(
        drivername="mysql+mysqlconnector",
        username=USER,
        password=PASS,
        host=HOST,
        port=PORT,
        database=DB,
    )

    ENGINE = create_engine(
        url,
        pool_size=10,        
        max_overflow=10,    
        pool_timeout=5,      
        pool_recycle=3600,   
        pool_use_lifo=True,
        isolation_level="READ COMMITTED",
        future=True,
    )

engine = ENGINE
