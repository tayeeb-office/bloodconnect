"""Start the website on this computer.

    python run_web.py            open http://127.0.0.1:8000
    python run_web.py --reset    start again with a fresh demo database

Needs FastAPI (pip install -r requirements.txt). The first start makes bloodconnect.db.
"""
import argparse

import uvicorn

from api.db import database_path
from api.demo import DEMO_PASSWORD, create_demo_database


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="delete the demo database and make a new one")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    path = database_path()
    if args.reset:
        path.unlink(missing_ok=True)
    if not path.exists():
        print("Making the demo database ...")
        create_demo_database(path)
    print(f"""
Website   : http://127.0.0.1:{args.port}
API test  : http://127.0.0.1:{args.port}/docs
Hospital  : hospital1@demo.test  /  {DEMO_PASSWORD}   (hospital1 to hospital10)
Admin     : admin@demo.test      /  {DEMO_PASSWORD}
Stop with : Ctrl + C
""")
    uvicorn.run("api.main:app", host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
