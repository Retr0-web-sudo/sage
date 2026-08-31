"""Library wrappers — read/write/flag pages through sage-api."""
from .transport import Transport


class LibraryClient:
    def __init__(self, transport: Transport) -> None:
        self._t = transport

    def catalog(self) -> dict:
        return self._t.get("/v1/library/catalog")

    def shelves(self) -> list[str]:
        return self._t.get("/v1/library/shelves")["shelves"]

    def desk(self) -> list[str]:
        return self._t.get("/v1/library/desk")["pages"]

    def shelf(self, name: str) -> list[str]:
        return self._t.get(f"/v1/library/shelf/{name}")["pages"]

    def get_page(self, path: str) -> str:
        return self._t.get("/v1/library/page", params={"path": path})["content"]

    def write_page(self, path: str, content: str, message: str | None = None) -> dict:
        return self._t.post(
            "/v1/library/page",
            {"path": path, "content": content, "message": message},
        )

    def append(self, path: str, content: str, message: str | None = None) -> dict:
        return self._t.post(
            "/v1/library/page/append",
            {"path": path, "content": content, "message": message},
        )

    def set_status(self, path: str, status: str) -> dict:
        return self._t.post(
            "/v1/library/page/status",
            {"path": path, "status": status},
        )

    def flag(self, path: str, kind: str) -> dict:
        """kind = 'consolidation' or 'split'"""
        return self._t.post(
            "/v1/library/page/flag",
            {"path": path, "flag": kind},
        )
