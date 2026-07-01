import argparse
import json
import logging
import logging.config
import os

log_level = os.getenv("LOG_LEVEL", "INFO")

logging.config.dictConfig(
    {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
            }
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "level": log_level,
                "stream": "ext://sys.stdout",
                "formatter": "standard",
            }
        },
        "root": {"level": log_level, "handlers": ["console"]},
    }
)

from label_studio_ml.api import init_app
from model import SectionInsulatorYOLO

_DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def get_kwargs_from_config(config_path=_DEFAULT_CONFIG_PATH):
    if not os.path.exists(config_path):
        return {}
    with open(config_path, encoding="utf-8") as f:
        config = json.load(f)
    assert isinstance(config, dict)
    return config


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Section insulator YOLO ML backend")
    parser.add_argument("-p", "--port", dest="port", type=int, default=9090)
    parser.add_argument("--host", dest="host", type=str, default="0.0.0.0")
    parser.add_argument("--debug", dest="debug", action="store_true")
    args = parser.parse_args()

    kwargs = get_kwargs_from_config()
    app = init_app(model_class=SectionInsulatorYOLO, **kwargs)
    app.run(host=args.host, port=args.port, debug=args.debug)
else:
    app = init_app(model_class=SectionInsulatorYOLO)
