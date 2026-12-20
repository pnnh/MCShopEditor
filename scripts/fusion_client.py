"""HTTP client for MCFusionAgent /rpc (Bearer token)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import requests


class FusionError(Exception):
    """Base error for bridge RPC failures with a user-facing message."""


class FusionConnectionError(FusionError):
    """Cannot reach the HTTP bridge (game closed / wrong port / bind failed)."""


class FusionRpcError(FusionError):
    """Bridge responded but returned a JSON-RPC or HTTP error."""


def _friendly_connection_message(base_url: str, exc: BaseException) -> str:
    return (
        f"无法连接 MCFusionAgent 桥接：{base_url}\n"
        f"原因：{exc}\n"
        "请确认：\n"
        "  1) 游戏客户端已启动并进入世界（单机/局域网由客户端桥接，默认端口 25610）\n"
        "  2) mcfusionagent-client.toml 中 bridge.enabled=true，且 authToken 与 --token 一致\n"
        "  3) 若用专用服务器桥接，请改 --base-url 指向 25611（或配置中的端口）\n"
        "  4) 关闭游戏后桥接会停止监听，需重新进世界后再导出"
    )


class FusionClient:
    def __init__(self, base_url: str, token: str, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self._id = 0

    @classmethod
    def from_args(
        cls,
        base_url: str | None = None,
        token: str | None = None,
        discovery: str | None = None,
    ) -> "FusionClient":
        url = base_url or os.environ.get("MCFUSION_BASE_URL", "http://127.0.0.1:25610")
        tok = token or os.environ.get("MCFUSION_TOKEN", "")
        disc = discovery or os.environ.get("MCFUSION_DISCOVERY", "")
        if disc:
            path = Path(disc).expanduser()
            if not path.is_file():
                raise FusionError(f"discovery 文件不存在：{path}")
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                raise FusionError(f"无法读取 discovery 文件 {path}：{e}") from e
            url = doc.get("url") or url
            tok = doc.get("token") or tok
        if not tok:
            raise FusionError(
                "缺少令牌：请传 --token、设置环境变量 MCFUSION_TOKEN，"
                "或启用 writeDiscoveryFile 后用 --discovery 指向 discovery JSON"
            )
        return cls(url, tok)

    def rpc(self, method: str, params: dict[str, Any] | None = None) -> Any:
        self._id += 1
        payload = {"method": method, "params": params or {}, "id": self._id}
        url = f"{self.base_url}/rpc"
        try:
            r = requests.post(
                url,
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Content-Type": "application/json",
                },
                data=json.dumps(payload),
                timeout=self.timeout,
            )
        except requests.exceptions.ConnectionError as e:
            raise FusionConnectionError(_friendly_connection_message(self.base_url, e)) from e
        except requests.exceptions.Timeout as e:
            raise FusionConnectionError(
                f"连接超时：{self.base_url}（method={method}，timeout={self.timeout}s）。\n"
                "游戏可能卡顿，或物品列表过大导致单次请求过慢；可稍后重试。"
            ) from e
        except requests.exceptions.RequestException as e:
            raise FusionConnectionError(
                f"请求失败：{self.base_url}（method={method}）：{e}"
            ) from e

        try:
            r.raise_for_status()
        except requests.exceptions.HTTPError as e:
            detail = ""
            try:
                detail = r.text[:500]
            except Exception:
                pass
            if r.status_code in (401, 403):
                raise FusionRpcError(
                    f"鉴权失败 HTTP {r.status_code}：请检查 --token / MCFUSION_TOKEN "
                    f"是否与游戏配置 authToken 一致。\n{detail}"
                ) from e
            raise FusionRpcError(f"HTTP {r.status_code} 调用 {method} 失败：{detail or e}") from e

        try:
            body = r.json()
        except ValueError as e:
            raise FusionRpcError(f"桥接返回非 JSON（method={method}）：{r.text[:200]}") from e

        if "error" in body and body["error"]:
            err = body["error"]
            raise FusionRpcError(f"RPC {method} 错误 {err.get('code')}: {err.get('message')}")
        return body.get("result")

    def capabilities(self) -> dict[str, Any]:
        return self.rpc("fusion.capabilities")

    def list_items(
        self,
        *,
        query: str | None = None,
        namespace: str | None = None,
        tag: str | None = None,
        page: int = 0,
        page_size: int = 64,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page, "pageSize": page_size}
        if query:
            params["query"] = query
        if namespace:
            params["namespace"] = namespace
        if tag:
            params["tag"] = tag
        return self.rpc("fusion.items.list", params)

    def get_item(self, item_id: str) -> dict[str, Any]:
        return self.rpc("fusion.items.get", {"item": item_id})

    def cost_status(self) -> dict[str, Any]:
        return self.rpc("fusion.cost.status")

    def get_cost(self, item_id: str) -> dict[str, Any]:
        return self.rpc("fusion.cost.get", {"item": item_id})

    def fetch_icon_png(self, icon_rel: str) -> tuple[bytes, dict[str, str]]:
        """GET /iconscache/{rel} with Bearer; returns (body, response headers of interest)."""
        rel = icon_rel.lstrip("/")
        url = f"{self.base_url}/iconscache/{rel}"
        try:
            r = requests.get(
                url,
                headers={"Authorization": f"Bearer {self.token}"},
                timeout=self.timeout,
            )
        except requests.exceptions.ConnectionError as e:
            raise FusionConnectionError(_friendly_connection_message(self.base_url, e)) from e
        except requests.exceptions.Timeout as e:
            raise FusionConnectionError(
                f"拉取图标超时：{url}（timeout={self.timeout}s）"
            ) from e
        except requests.exceptions.RequestException as e:
            raise FusionConnectionError(f"拉取图标失败：{url}：{e}") from e

        if r.status_code in (401, 403):
            raise FusionRpcError(
                f"鉴权失败 HTTP {r.status_code}：拉取图标时令牌无效。\n{r.text[:300]}"
            )
        if r.status_code == 404:
            raise FusionRpcError(f"图标不存在：{rel}")
        if r.status_code == 503:
            raise FusionRpcError(f"图标不可用（503）：{r.text[:300]}")
        if r.status_code >= 400:
            raise FusionRpcError(f"拉取图标 HTTP {r.status_code}：{r.text[:300]}")

        headers = {
            "content-type": r.headers.get("Content-Type", "image/png"),
            "cache-control": r.headers.get("Cache-Control", "public, max-age=86400"),
        }
        return r.content, headers
