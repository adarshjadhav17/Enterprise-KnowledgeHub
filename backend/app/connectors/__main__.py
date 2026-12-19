"""Check local settings without sending requests or displaying configured values."""
from app.config import get_settings
from app.connectors.registry import ADAPTERS, selected_providers


def main() -> None:
    settings = get_settings()
    failed = False
    for source, mode in selected_providers(settings).items():
        try:
            ADAPTERS[source](settings)
        except ValueError as exc:
            status = str(exc)
        else:
            status = "Fields present. Credentials unverified."
        if mode == "live":
            status += " Live transport unavailable."
            failed = True
        elif mode == "sync":
            status += " Requires an injected change feed."
        elif mode != "mock":
            mode = "unknown"
            failed = True
        print(f"{source} ({mode}) — {status}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
