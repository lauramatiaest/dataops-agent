"""Arranca la interfaz web en http://127.0.0.1:8000 (uv run python -m interfaz)."""

from __future__ import annotations

import uvicorn

from interfaz.servidor import Ajustes, crear_app


def main() -> None:
    ajustes = Ajustes()
    ajustes.comprobar()
    print(f"DataOps Agent: abre http://127.0.0.1:{ajustes.puerto} en el navegador")
    uvicorn.run(crear_app(ajustes), host="127.0.0.1", port=ajustes.puerto,
                log_level="warning")


if __name__ == "__main__":
    main()
