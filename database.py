import aiosqlite
from config import DB_PATH

DEFAULT_SERVICES = [
    ("cargo", "Грузоперевозки", "Газели, фургоны", "Перевозка", "от 800 ₽/ч", "🚚"),
    ("movers", "Грузчики", "Переезды, погрузка", "Перевозка", "от 450 ₽/ч", "📦"),
    ("organizers", "Организаторы", "Праздники, события", "Праздники", "Под ключ", "🎉"),
    ("locations", "Аренда локаций", "Залы, лофты, студии", "Праздники", "от 2000 ₽/ч", "🏛️"),
    ("photo", "Фотосъёмка", "Праздники, репортаж", "Праздники", "от 2500 ₽/ч", "📷"),
    ("general_clean", "Генеральная уборка", "Уборка квартир, домов", "Уборка", "от 1900 ₽", "🧹"),
    ("furniture_clean", "Чистка мебели и ковров", "Химчистка на дому", "Уборка", "от 1200 ₽", "🛋️"),
    ("windows", "Мойка окон", "Окна, балконы, витрины", "Уборка", "от 400 ₽", "🪟"),
]


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS services (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                subtitle TEXT NOT NULL,
                category TEXT NOT NULL,
                price_label TEXT NOT NULL,
                icon TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vk_user_id INTEGER NOT NULL,
                user_name TEXT NOT NULL,
                service_id TEXT NOT NULL,
                service_title TEXT NOT NULL,
                price_label TEXT NOT NULL,
                date_time TEXT NOT NULL,
                address TEXT NOT NULL,
                phone TEXT NOT NULL,
                comment TEXT DEFAULT '',
                status TEXT DEFAULT 'new',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for s in DEFAULT_SERVICES:
            await db.execute(
                "INSERT OR IGNORE INTO services (id, title, subtitle, category, price_label, icon) VALUES (?, ?, ?, ?, ?, ?)",
                s,
            )
        await db.commit()


async def get_services():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM services") as cur:
            return [dict(row) for row in await cur.fetchall()]


async def create_order(data: dict) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            INSERT INTO orders (vk_user_id, user_name, service_id, service_title, price_label, date_time, address, phone, comment)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["vk_user_id"],
                data["user_name"],
                data["service_id"],
                data["service_title"],
                data["price_label"],
                data["date_time"],
                data["address"],
                data["phone"],
                data.get("comment", ""),
            ),
        )
        await db.commit()
        return cur.lastrowid


async def get_user_orders(vk_user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM orders WHERE vk_user_id = ? ORDER BY id DESC",
            (vk_user_id,),
        ) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def get_order_by_id(order_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def update_order_status(order_id: int, status: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
        await db.commit()
