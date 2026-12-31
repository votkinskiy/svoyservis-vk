import asyncio
import base64
import hashlib
import hmac
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl, urlencode

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from bot import notify_new_order, run_longpoll, send_message
from config import ADMIN_VK_ID, PORT, VK_APP_SECRET, VK_GROUP_ID
from database import (
    create_order,
    get_order_by_id,
    get_services,
    get_user_orders,
    init_db,
    update_order_status,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    bot_task = asyncio.create_task(run_longpoll())
    yield
    bot_task.cancel()


app = FastAPI(title="VK Services Mini App", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


def verify_vk_sign(launch_params: str) -> bool:
    """Проверка подписи VK Mini Apps (если задан VK_APP_SECRET и переданы параметры запуска)."""
    if not VK_APP_SECRET or not launch_params:
        return True
    query = dict(parse_qsl(launch_params.lstrip("?"), keep_blank_values=True))
    sign = query.get("sign")
    if not sign:
        return False
    vk_subset = sorted((k, v) for k, v in query.items() if k.startswith("vk_"))
    encoded = urlencode(vk_subset)
    digest = hmac.new(VK_APP_SECRET.encode(), encoded.encode(), hashlib.sha256).digest()
    expected = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return hmac.compare_digest(expected, sign)


class OrderIn(BaseModel):
    vk_user_id: int
    user_name: str
    service_id: str
    service_title: str
    price_label: str
    date_time: str
    address: str
    phone: str
    comment: str = ""
    launch_params: str = ""


class QuestionIn(BaseModel):
    vk_user_id: int
    user_name: str
    text: str


@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.get("/api/config")
async def api_config():
    return {"group_id": VK_GROUP_ID}


@app.get("/api/services")
async def api_services():
    return await get_services()


@app.post("/api/orders")
async def api_create_order(order: OrderIn):
    if not verify_vk_sign(order.launch_params):
        raise HTTPException(status_code=403, detail="Invalid VK signature")
    order_dict = order.model_dump()
    order_id = await create_order(order_dict)
    asyncio.create_task(notify_new_order(order_id, order_dict))
    return {"ok": True, "order_id": order_id}


@app.get("/api/orders/{vk_user_id}")
async def api_user_orders(vk_user_id: int):
    return await get_user_orders(vk_user_id)


@app.post("/api/orders/{order_id}/cancel")
async def api_cancel_order(order_id: int):
    order = await get_order_by_id(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    await update_order_status(order_id, "cancelled")
    if ADMIN_VK_ID:
        asyncio.create_task(
            send_message(ADMIN_VK_ID, f"❌ Клиент отменил заявку №{order_id} ({order['service_title']}).")
        )
    return {"ok": True}


@app.post("/api/question")
async def api_question(q: QuestionIn):
    if ADMIN_VK_ID:
        asyncio.create_task(
            send_message(
                ADMIN_VK_ID,
                f"❓ Вопрос из мини-приложения от [id{q.vk_user_id}|{q.user_name}]:\n{q.text}",
            )
        )
    return {"ok": True}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=PORT)
