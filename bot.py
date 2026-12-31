import asyncio
import json
import random
import httpx
from config import VK_GROUP_TOKEN, VK_GROUP_ID, VK_APP_ID, ADMIN_VK_ID
from database import get_order_by_id, update_order_status

VK_API_URL = "https://api.vk.com/method/"
VK_API_VERSION = "5.199"

STATUS_TEXT = {
    "new": "🆕 Новая заявка",
    "in_progress": "🛠 В работе",
    "done": "✅ Выполнена",
    "cancelled": "❌ Отменена",
}


async def vk_call(method: str, params: dict):
    if not VK_GROUP_TOKEN:
        return None
    payload = {**params, "access_token": VK_GROUP_TOKEN, "v": VK_API_VERSION}
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(f"{VK_API_URL}{method}", data=payload)
        data = r.json()
        if "error" in data:
            print(f"[VK API Error] {method}: {data['error']}")
            return None
        return data.get("response")


async def send_message(peer_id: int, text: str, keyboard: dict | None = None):
    if not peer_id or not VK_GROUP_TOKEN:
        return
    params = {
        "peer_id": peer_id,
        "message": text,
        "random_id": random.randint(1, 2_000_000_000),
    }
    if keyboard:
        params["keyboard"] = json.dumps(keyboard, ensure_ascii=False)
    await vk_call("messages.send", params)


async def notify_new_order(order_id: int, data: dict):
    client_text = (
        f"✅ Заявка №{order_id} принята!\n\n"
        f"Услуга: {data['service_title']} ({data['price_label']})\n"
        f"Дата и время: {data['date_time']}\n"
        f"Адрес: {data['address']}\n"
        f"Телефон: {data['phone']}\n"
    )
    if data.get("comment"):
        client_text += f"Комментарий: {data['comment']}\n"
    client_text += "\nМастер скоро свяжется с вами. Статус заявки доступен в мини-приложении."

    if data["vk_user_id"] > 0:
        await send_message(data["vk_user_id"], client_text)

    if ADMIN_VK_ID:
        admin_text = (
            f"📥 Новая заявка №{order_id}\n"
            f"Клиент: [id{data['vk_user_id']}|{data['user_name']}]\n"
            f"Услуга: {data['service_title']} ({data['price_label']})\n"
            f"Когда: {data['date_time']}\n"
            f"Адрес: {data['address']}\n"
            f"Телефон: {data['phone']}\n"
            f"Комментарий: {data.get('comment') or '—'}"
        )
        keyboard = {
            "inline": True,
            "buttons": [
                [
                    {
                        "action": {
                            "type": "callback",
                            "label": "В работу",
                            "payload": {"cmd": "status", "id": order_id, "st": "in_progress"},
                        },
                        "color": "primary",
                    },
                    {
                        "action": {
                            "type": "callback",
                            "label": "Выполнено",
                            "payload": {"cmd": "status", "id": order_id, "st": "done"},
                        },
                        "color": "positive",
                    },
                ],
                [
                    {
                        "action": {
                            "type": "callback",
                            "label": "Отменить",
                            "payload": {"cmd": "status", "id": order_id, "st": "cancelled"},
                        },
                        "color": "negative",
                    }
                ],
            ],
        }
        await send_message(ADMIN_VK_ID, admin_text, keyboard)


async def handle_event(event: dict):
    etype = event.get("type")
    obj = event.get("object", {})

    if etype == "message_new":
        msg = obj.get("message", {})
        peer_id = msg.get("peer_id")
        text = (msg.get("text") or "").strip()
        if not peer_id:
            return

        if ADMIN_VK_ID and peer_id != ADMIN_VK_ID and text:
            await send_message(
                ADMIN_VK_ID,
                f"💬 Сообщение от [id{peer_id}|пользователя]:\n{text}",
            )

        keyboard = None
        if VK_APP_ID:
            keyboard = {
                "inline": True,
                "buttons": [[{
                    "action": {
                        "type": "open_app",
                        "app_id": VK_APP_ID,
                        "label": "Открыть каталог услуг",
                    }
                }]],
            }
        await send_message(
            peer_id,
            "👋 Привет! Выберите нужную услугу в нашем мини-приложении или напишите ваш вопрос прямо сюда — ответим в ближайшее время.",
            keyboard,
        )

    elif etype == "message_event":
        payload = obj.get("payload") or {}
        if payload.get("cmd") == "status":
            order_id = int(payload["id"])
            new_status = payload["st"]
            await update_order_status(order_id, new_status)
            order = await get_order_by_id(order_id)

            await vk_call("messages.sendMessageEventAnswer", {
                "event_id": obj["event_id"],
                "user_id": obj["user_id"],
                "peer_id": obj["peer_id"],
                "event_data": json.dumps({
                    "type": "show_snackbar",
                    "text": f"Заявка №{order_id}: {STATUS_TEXT.get(new_status, new_status)}",
                }, ensure_ascii=False),
            })

            if order and order["vk_user_id"] > 0:
                await send_message(
                    order["vk_user_id"],
                    f"🔔 Обновление по заявке №{order_id} ({order['service_title']}):\n"
                    f"Новый статус: {STATUS_TEXT.get(new_status, new_status)}",
                )


async def run_longpoll():
    if not VK_GROUP_TOKEN or not VK_GROUP_ID:
        print("[Bot] VK_GROUP_TOKEN или VK_GROUP_ID не заданы. Long Poll отключён.")
        return

    print("[Bot] Запуск VK Long Poll...")
    while True:
        try:
            lp = await vk_call("groups.getLongPollServer", {"group_id": VK_GROUP_ID})
            if not lp:
                await asyncio.sleep(5)
                continue
            server, key, ts = lp["server"], lp["key"], lp["ts"]

            async with httpx.AsyncClient(timeout=35.0) as client:
                while True:
                    resp = await client.get(
                        server,
                        params={"act": "a_check", "key": key, "ts": ts, "wait": 25},
                    )
                    data = resp.json()
                    if "failed" in data:
                        if data["failed"] == 1:
                            ts = data["ts"]
                            continue
                        break
                    ts = data["ts"]
                    for ev in data.get("updates", []):
                        asyncio.create_task(handle_event(ev))
        except Exception as e:
            print(f"[Bot] Ошибка Long Poll: {e}")
            await asyncio.sleep(5)
