import logging
from collections.abc import MutableMapping
from typing import Any

import structlog


SENSITIVE_FIELDS = {"password", "token", "api_key", "authorization", "secret"}
_configured = False


def redact_sensitive_fields(
	logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
	for field_name in tuple(event_dict):
		if field_name.casefold() in SENSITIVE_FIELDS:
			event_dict[field_name] = "***"
	return event_dict


def configure_logging() -> None:
	global _configured
	if _configured:
		return

	timestamper = structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp")
	shared_processors = [
		structlog.contextvars.merge_contextvars,
		structlog.processors.add_log_level,
		timestamper,
		redact_sensitive_fields,
	]
	formatter = structlog.stdlib.ProcessorFormatter(
		foreign_pre_chain=[*shared_processors, structlog.processors.format_exc_info],
		processors=[
			structlog.stdlib.ProcessorFormatter.remove_processors_meta,
			structlog.processors.format_exc_info,
			structlog.processors.JSONRenderer(),
		],
	)

	app_logger = logging.getLogger("app")
	app_logger.setLevel(logging.INFO)
	app_logger.propagate = False
	if not any(getattr(handler, "_netpulse_json_handler", False) for handler in app_logger.handlers):
		handler = logging.StreamHandler()
		handler.setLevel(logging.INFO)
		handler.setFormatter(formatter)
		handler._netpulse_json_handler = True
		app_logger.addHandler(handler)

	structlog.configure(
		processors=[
			*shared_processors,
			structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
		],
		logger_factory=structlog.stdlib.LoggerFactory(),
		wrapper_class=structlog.stdlib.BoundLogger,
		cache_logger_on_first_use=True,
	)
	_configured = True