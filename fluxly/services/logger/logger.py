import logging
import sys
import threading
from typing import Any

from loguru import logger
from pydantic import BaseModel, ConfigDict

from fluxly.services.logger.config import LoggerConfig

_LOGURU_DEFAULT_SINK_ID = 0
_sink_lock = threading.Lock()
_sink_ids: list[int] = []


def _write_stdout(message: str) -> None:
    sys.stdout.write(message)
    sys.stdout.flush()


class LoggerService(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    config: LoggerConfig
    handlers: list[logging.Handler] = []
    extra_params: dict[str, str] = {}

    def model_post_init(self, __context: Any) -> None:
        if self.config.file or self.handlers or self.config.level != "INFO":
            self.configure()

    def set_extra_params(self, extra_params: dict[str, str]) -> None:
        self.extra_params = extra_params

    def configure(self) -> None:
        """Change shared sinks explicitly; creating or binding a run logger does not."""
        handler_kwargs: dict[str, Any] = {
            "level": self.config.level,
            "format": self.__format_record,
            "diagnose": False,
        }
        with _sink_lock:
            for sink_id in _sink_ids:
                try:
                    logger.remove(sink_id)
                except ValueError:
                    pass
            _sink_ids.clear()
            _sink_ids.append(logger.add(_write_stdout, **handler_kwargs))
            if self.config.file:
                _sink_ids.append(
                    logger.add(self.config.file, serialize=True, **handler_kwargs)
                )
            for handler in self.handlers:
                _sink_ids.append(logger.add(handler, **handler_kwargs))

    def add_handler(self, handler: logging.Handler) -> None:
        self.handlers.append(handler)
        self.configure()

    def remove_handler(self, handler: logging.Handler) -> None:
        if handler in self.handlers:
            self.handlers.remove(handler)
        self.configure()

    def info(self, msg: object) -> None:
        self._log("INFO", msg)

    def debug(self, msg: object) -> None:
        self._log("DEBUG", msg)

    def warning(self, msg: object) -> None:
        self._log("WARNING", msg)

    def error(self, msg: object) -> None:
        self._log("ERROR", msg)

    def exception(self, msg: object) -> None:
        self._log("ERROR", msg, exception=True)

    def _log(self, level: str, message: object, *, exception: bool = False) -> None:
        logger.bind(**self.extra_params).opt(exception=exception).log(
            level, self.__wrap_message(message)
        )

    def __wrap_message(self, msg: object) -> str:
        if not isinstance(msg, str):
            msg = str(msg)
        return (
            msg
            if len(msg) <= self.config.max_print_length
            else msg[: self.config.max_print_length - 3] + "..."
        )

    @staticmethod
    def __format_record(record: dict[str, Any]) -> str:
        dt_local = record["time"].astimezone()  # keep local timezone
        time_local_str = dt_local.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        epoch_ms = int(record["time"].timestamp() * 1000)
        level_name = record["level"].name

        extra = " ".join(f"{key}={value}" for key, value in record["extra"].items())
        extras_section = f"- {extra} " if extra else ""
        prefix = f"{time_local_str} {epoch_ms} - {level_name} {extras_section}- "

        message = record["message"]
        if not isinstance(message, str):
            message = str(message)

        lines = message.splitlines() or [""]
        # Substitute the rendered text after Loguru parses its format and color tags.
        record["fluxly_formatted_text"] = "\n".join(prefix + line for line in lines)
        return "{fluxly_formatted_text}\n"


try:
    logger.remove(_LOGURU_DEFAULT_SINK_ID)
except ValueError:
    pass  # The host application may already have removed Loguru's default sink.

LoggerService(config=LoggerConfig()).configure()
