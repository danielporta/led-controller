"""LED Controller: local web control for Magic Home LED controllers."""

import logging


def main() -> None:
    import uvicorn

    from .app import create_app
    from .config import Settings

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env()
    uvicorn.run(create_app(), host=settings.host, port=settings.port, proxy_headers=True)
