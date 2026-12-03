"""Shared browser-origin and deployment configuration."""

import os
import warnings


def allowed_origins():
    origins = set()

    if os.getenv("CINECREW_PRODUCTION") != "1":
        origins.update(
            f"http://{host}:{port}"
            for host in ("localhost", "127.0.0.1")
            for port in (5173, 5174, 4173)
        )

    origins.update(
        x.strip().rstrip("/")
        for x in os.getenv(
            "CINECREW_ALLOWED_ORIGINS", ""
        ).split(",")
        if x.strip()
    )

    return sorted(origins)


def validate_deployment():
    if os.getenv("CINECREW_PRODUCTION") != "1":
        return

    if not os.getenv("CINECREW_DATA_DIR"):
        if os.getenv("CINECREW_ALLOW_EPHEMERAL") != "1":
            raise RuntimeError(
                "Production requires CINECREW_DATA_DIR "
                "or explicit ephemeral storage permission"
            )

        warnings.warn(
            "Running with temporary storage. "
            "Local production data may be lost on restart.",
            RuntimeWarning
        )

    if os.getenv("CINECREW_SECURE_COOKIE") != "1":
        raise RuntimeError(
            "Production requires secure cookies"
        )

    if not allowed_origins() or any(
        not x.startswith("https://") or "*" in x
        for x in allowed_origins()
    ):
        raise RuntimeError(
            "Configure exact HTTPS production origins"
        )