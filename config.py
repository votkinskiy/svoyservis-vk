import os
from dotenv import load_dotenv

load_dotenv()

VK_GROUP_TOKEN = os.getenv("VK_GROUP_TOKEN", "")
VK_GROUP_ID = int(os.getenv("VK_GROUP_ID", "0"))
VK_APP_ID = int(os.getenv("VK_APP_ID", "0"))
VK_APP_SECRET = os.getenv("VK_APP_SECRET", "")
ADMIN_VK_ID = int(os.getenv("ADMIN_VK_ID", "0"))
PORT = int(os.getenv("PORT", "8000"))
DB_PATH = os.getenv("DB_PATH", "services.db")
