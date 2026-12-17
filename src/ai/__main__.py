"""python -m src.ai {serve,shadow,health} (m16_14).

serve   the AI service (uvicorn; --host 127.0.0.1 --port 8600; Docker: --host 0.0.0.0)
shadow  the ai_shadow process: scores the live node through the service (LEWS_AI_URL), writes ai_score
health  prints GET /health of the service (exit 1 when it is not OK)
"""
import argparse
import json
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m src.ai")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8600)
    w = sub.add_parser("shadow")
    w.add_argument("--url", default=None)
    w.add_argument("--db", default=None, help="live database URL (default LEWS_LIVE_DB_URL > LEWS_DB_URL > SQLite)")
    w.add_argument("--tick", type=float, default=1.0)
    h = sub.add_parser("health")
    h.add_argument("--url", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "serve":
        import uvicorn

        from src.ai.service import create_app
        uvicorn.run(create_app(), host=a.host, port=a.port, log_level="info")
    elif a.cmd == "shadow":
        from src.ai.client import Client
        from src.ai.shadow import Shadow, ensure_schema
        from src.live.store import Store
        Shadow(ensure_schema(Store(a.db)), Client(a.url)).serve(a.tick)
    else:
        from src.ai.client import AIUnavailable, Client
        try:
            print(json.dumps(Client(a.url).health(), ensure_ascii=False, indent=1))
        except AIUnavailable as e:
            print(f"AI service not OK: {e}")
            sys.exit(1)


if __name__ == "__main__":
    main()
