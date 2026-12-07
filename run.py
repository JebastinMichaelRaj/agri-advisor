"""Start the web application.

    python run.py                 # development server
    python run.py --production    # Waitress production server
"""
import argparse

from app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Agriculture Advisory System")
    parser.add_argument("--production", action="store_true", help="serve with Waitress")
    args = parser.parse_args()

    app = create_app()
    host, port = app.config["HOST"], app.config["PORT"]
    print(f"Agriculture Advisory System running at http://{host}:{port}")

    if args.production:
        import logging

        from waitress import serve

        # Waitress adds a root log handler; without this every line prints twice.
        logging.getLogger("app").propagate = False

        serve(app, host=host, port=port)
    else:
        app.run(host=host, port=port, debug=app.config["DEBUG"])


if __name__ == "__main__":
    main()
