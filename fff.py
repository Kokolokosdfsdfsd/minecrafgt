import asyncio
import aiohttp
import json
import os
from datetime import datetime
from typing import Dict, Optional

from aiogram import Bot, Dispatcher, F, BaseMiddleware
from aiogram.filters import StateFilter
from aiogram.types import (
    Message, ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
    CallbackQuery, ReplyKeyboardRemove
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.storage.memory import MemoryStorage
from aiohttp import web

# =========================================================
# НАСТРОЙКИ
# =========================================================

TOKEN = "7997666086:AAE_psOLwP7UT5mecxkLvjmE_ihHWtSM6AQ"
CRYPTO_BOT_TOKEN = "584710:AAtD87zzLOvKArMkihQt1Q1bUVL2kLKzvru"
ADMIN_ID = 6313541727

API_URL = "https://pay.crypt.bot/api"

# =========================================================
# ФАЙЛЫ ДАННЫХ
# =========================================================

USERS_FILE = "users.json"
USERS_DATA_FILE = "users_data.json"
PROMOCODES_FILE = "promocodes.json"
CATEGORIES_FILE = "categories.json"
PRODUCTS_FILE = "products.json"
WELCOME_MEDIA_FILE = "welcome_media.json"
BANNED_USERS_FILE = "banned_users.json"
SETTINGS_FILE = "settings.json"

users = set()
users_data = {}
promocodes = {}
DB_CATEGORIES = {}
DB_PRODUCTS = {}
cat_counter = 0
banned_users = set()

NOTIFICATION_MEDIA_FILE_ID: Optional[str] = None
NOTIFICATION_MEDIA_TYPE: Optional[str] = None

WELCOME_MEDIA_FILE_ID: Optional[str] = None
WELCOME_MEDIA_TYPE: Optional[str] = None

processed_invoices = set()
pending_payments = {}

support_contact = "@KyroStoreSupport"
ads_contact = "@YourAdManager"

# =========================================================
# ЗАГРУЗКА / СОХРАНЕНИЕ
# =========================================================

def load_all():
    global users, users_data, promocodes, DB_CATEGORIES, DB_PRODUCTS, cat_counter, banned_users
    global NOTIFICATION_MEDIA_FILE_ID, NOTIFICATION_MEDIA_TYPE
    global WELCOME_MEDIA_FILE_ID, WELCOME_MEDIA_TYPE
    global support_contact, ads_contact

    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            users = set(json.load(f))
    else:
        users = set()
    if os.path.exists(USERS_DATA_FILE):
        with open(USERS_DATA_FILE, "r", encoding="utf-8") as f:
            users_data = json.load(f)
    else:
        users_data = {}
    if os.path.exists(PROMOCODES_FILE):
        with open(PROMOCODES_FILE, "r", encoding="utf-8") as f:
            promocodes = json.load(f)
    else:
        promocodes = {}
    if os.path.exists(CATEGORIES_FILE):
        with open(CATEGORIES_FILE, "r", encoding="utf-8") as f:
            DB_CATEGORIES = json.load(f)
    else:
        DB_CATEGORIES = {}
    if os.path.exists(PRODUCTS_FILE):
        with open(PRODUCTS_FILE, "r", encoding="utf-8") as f:
            DB_PRODUCTS = json.load(f)
    else:
        DB_PRODUCTS = {}
    if DB_CATEGORIES:
        ids = [int(cid.split('_')[1]) for cid in DB_CATEGORIES if cid.startswith('cat_')]
        cat_counter = max(ids) if ids else 0

    if os.path.exists(WELCOME_MEDIA_FILE):
        with open(WELCOME_MEDIA_FILE, "r", encoding="utf-8") as f:
            wm = json.load(f)
            WELCOME_MEDIA_FILE_ID = wm.get("file_id")
            WELCOME_MEDIA_TYPE = wm.get("type")
    else:
        WELCOME_MEDIA_FILE_ID = None
        WELCOME_MEDIA_TYPE = None

    if os.path.exists(BANNED_USERS_FILE):
        with open(BANNED_USERS_FILE, "r", encoding="utf-8") as f:
            banned_users = set(json.load(f))
    else:
        banned_users = set()

    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            settings = json.load(f)
            support_contact = settings.get("support_contact", "@KyroStoreSupport")
            ads_contact = settings.get("ads_contact", "@YourAdManager")
    else:
        support_contact = "@KyroStoreSupport"
        ads_contact = "@YourAdManager"
        save_settings()

def save_settings():
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump({"support_contact": support_contact, "ads_contact": ads_contact}, f, ensure_ascii=False, indent=2)

def save_all():
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(users), f, ensure_ascii=False)
    with open(USERS_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(users_data, f, ensure_ascii=False, indent=2)
    with open(PROMOCODES_FILE, "w", encoding="utf-8") as f:
        json.dump(promocodes, f, ensure_ascii=False, indent=2)
    with open(CATEGORIES_FILE, "w", encoding="utf-8") as f:
        json.dump(DB_CATEGORIES, f, ensure_ascii=False, indent=2)
    with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
        json.dump(DB_PRODUCTS, f, ensure_ascii=False, indent=2)
    with open(WELCOME_MEDIA_FILE, "w", encoding="utf-8") as f:
        json.dump({"file_id": WELCOME_MEDIA_FILE_ID, "type": WELCOME_MEDIA_TYPE}, f)
    with open(BANNED_USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(banned_users), f, ensure_ascii=False)
    save_settings()

def init_user(user_id, referrer_id=None):
    if str(user_id) in users_data:
        return False
    users_data[str(user_id)] = {
        "balance": 0.0,
        "total_spent": 0.0,
        "orders": [],
        "deposits": [],
        "referrer": referrer_id,
        "referrals": [],
        "referral_earnings": 0.0,
        "referral_history": []
    }
    if referrer_id and str(referrer_id) in users_data:
        users_data[str(referrer_id)]["referrals"].append(user_id)
        save_all()
        return True
    save_all()
    return True

class SaveUserMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: Message, data: Dict) -> any:
        user_id = event.from_user.id
        if user_id in banned_users:
            await event.answer("❌ Вы забанены. Обратитесь к администратору.")
            return
        init_user(user_id)
        if user_id not in users:
            users.add(user_id)
            save_all()
        return await handler(event, data)

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())
dp.message.middleware(SaveUserMiddleware())

async def safe_edit_message(call: CallbackQuery, text: str, reply_markup=None, parse_mode=None, **kwargs):
    try:
        await call.message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode, **kwargs)
    except Exception:
        try:
            await call.message.delete()
        except:
            pass
        await call.message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode, **kwargs)

# =========================================================
# КЛАВИАТУРЫ
# =========================================================

def get_open_menu_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="ОТКРЫТЬ МЕНЮ")]],
        resize_keyboard=True,
        one_time_keyboard=False
    )

def main_menu_keyboard(user_id: int):
    if user_id in banned_users:
        return None
    buttons = [
        [InlineKeyboardButton(text="💵 Купить", callback_data="menu_buy")],
        [
            InlineKeyboardButton(text="👤 Профиль", callback_data="menu_profile"),
            InlineKeyboardButton(text="📦 Наличие товара", callback_data="menu_stock")
        ],
        [
            InlineKeyboardButton(text="💬 Поддержка", callback_data="menu_support"),
            InlineKeyboardButton(text="📢 Реклама", callback_data="menu_ads")
        ]
    ]
    if user_id == ADMIN_ID:
        buttons.append([InlineKeyboardButton(text="⚙️ Админка", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def profile_keyboard(hide_some_buttons=False):
    buttons = [
        [InlineKeyboardButton(text="История заказов", callback_data="profile_orders")],
        [InlineKeyboardButton(text="Реферальная система", callback_data="profile_ref")],
    ]
    if not hide_some_buttons:
        buttons.append([InlineKeyboardButton(text="Передать баланс", callback_data="profile_transfer")])
        buttons.append([InlineKeyboardButton(text="Промокод", callback_data="profile_promo")])
        buttons.append([InlineKeyboardButton(text="Пополнить баланс", callback_data="profile_deposit")])
        buttons.append([InlineKeyboardButton(text="История пополнений", callback_data="profile_deposits_history")])
    buttons.append([InlineKeyboardButton(text="Назад", callback_data="profile_back")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def admin_main_keyboard():
    buttons = [
        [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")],
        [InlineKeyboardButton(text="👥 Редактор пользователей", callback_data="admin_user_editor")],
        [InlineKeyboardButton(text="📂 Категории", callback_data="admin_categories")],
        [InlineKeyboardButton(text="📁 Редактор категорий", callback_data="admin_edit_categories")],
        [InlineKeyboardButton(text="➕ Добавить товар", callback_data="admin_add_product")],
        [InlineKeyboardButton(text="✏️ Редактировать товар", callback_data="admin_edit_product")],
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_mailing")],
        [InlineKeyboardButton(text="🖼 Уведомление медиа", callback_data="admin_notification_media")],
        [InlineKeyboardButton(text="🖼 Приветствие медиа", callback_data="admin_welcome_media")],
        [InlineKeyboardButton(text="🎫 Промокоды", callback_data="admin_promocodes")],
        [InlineKeyboardButton(text="🛠 Саппорт и реклама", callback_data="admin_contacts")],
        [InlineKeyboardButton(text="🔙 В главное меню", callback_data="admin_back_to_main")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def ref_system_keyboard():
    buttons = [
        [InlineKeyboardButton(text="📜 История начислений", callback_data="ref_history")],
        [InlineKeyboardButton(text="👥 Мои рефералы", callback_data="ref_list")],
        [InlineKeyboardButton(text="🔗 Реферальная ссылка", callback_data="ref_link")],
        [InlineKeyboardButton(text="🏆 Топ 10 рефереров", callback_data="ref_top")],
        [InlineKeyboardButton(text="🔙 Назад в профиль", callback_data="profile_back")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def contacts_settings_keyboard():
    buttons = [
        [InlineKeyboardButton(text="📞 Изменить контакт поддержки", callback_data="edit_support")],
        [InlineKeyboardButton(text="📢 Изменить контакт рекламы", callback_data="edit_ads")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_panel")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# =========================================================
# СОСТОЯНИЯ
# =========================================================

class AdminStates(StatesGroup):
    adding_category = State()
    entering_prod_name = State()
    entering_prod_price = State()
    entering_prod_descr = State()
    entering_prod_photo = State()
    entering_prod_data = State()
    entering_prod_doc = State()
    editing_name = State()
    editing_price = State()
    editing_descr = State()
    editing_doc = State()
    editing_category_name = State()
    adding_stock = State()
    waiting_mailing_message = State()
    waiting_mailing_confirm = State()
    waiting_notification_media = State()
    waiting_welcome_media = State()
    waiting_promo_name = State()
    waiting_promo_discount = State()
    waiting_promo_bonus = State()
    waiting_promo_max_uses = State()
    waiting_user_id = State()
    waiting_edit_balance = State()
    waiting_fake_order_name = State()
    waiting_fake_order_price = State()
    waiting_fake_order_date = State()
    waiting_fake_order_data = State()
    waiting_fake_order_doc = State()
    waiting_new_contact = State()

class ProfileStates(StatesGroup):
    waiting_transfer_user = State()
    waiting_transfer_amount = State()
    waiting_promocode = State()
    waiting_deposit_custom = State()
    waiting_quantity = State()

# =========================================================
# CRYPTO BOT API
# =========================================================

async def create_deposit_invoice(user_id, amount):
    url = f"{API_URL}/createInvoice"
    headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
    payload = {"asset": "USDT", "amount": str(amount), "description": f"Пополнение баланса {user_id}"}
    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload, headers=headers) as response:
            data = await response.json()
            if data.get("ok"):
                return data["result"]
    return None

async def create_payment_invoice(user_id, amount, description):
    url = f"{API_URL}/createInvoice"
    headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
    payload = {"asset": "USDT", "amount": str(amount), "description": description}
    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload, headers=headers) as response:
            data = await response.json()
            if data.get("ok"):
                return data["result"]
    return None

async def check_invoice(invoice_id):
    url = f"{API_URL}/getInvoices"
    headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
    params = {"invoice_ids": invoice_id}
    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers, params=params) as response:
            data = await response.json()
            if not data.get("ok"):
                return False
            items = data["result"]["items"]
            if not items:
                return False
            return items[0]["status"] == "paid"

# =========================================================
# ВЕБ-СЕРВЕР ДЛЯ HEALTH CHECK (ЧТОБЫ НЕ БЫЛО "UNEXPOSED SERVICE")
# =========================================================

async def health_check(request):
    return web.Response(text="OK")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8080)
    await site.start()
    print("✅ Веб-сервер для health check запущен на порту 8080")

# =========================================================
# ОСНОВНЫЕ ОБРАБОТЧИКИ
# =========================================================

@dp.message(F.text == "/start")
async def start_cmd(message: Message):
    global WELCOME_MEDIA_FILE_ID, WELCOME_MEDIA_TYPE
    if message.from_user.id in banned_users:
        await message.answer("❌ Вы забанены. Обратитесь к администратору.")
        return
    args = message.text.split()
    referrer = None
    if len(args) > 1 and args[1].startswith("ref_"):
        referrer = int(args[1].split("_")[1])
        if referrer == message.from_user.id:
            referrer = None
    init_user(message.from_user.id, referrer)
    users.add(message.from_user.id)
    save_all()

    text = "✨ **META SHOP** ✨\n\nДобро пожаловать!\nВыберите действие в меню ниже."

    await message.answer(
        text="⚡️",
        reply_markup=get_open_menu_keyboard()
    )

    if WELCOME_MEDIA_FILE_ID and WELCOME_MEDIA_TYPE:
        try:
            if WELCOME_MEDIA_TYPE == 'photo':
                await message.answer_photo(
                    photo=WELCOME_MEDIA_FILE_ID,
                    caption=text,
                    parse_mode="Markdown",
                    reply_markup=main_menu_keyboard(message.from_user.id)
                )
            elif WELCOME_MEDIA_TYPE == 'animation':
                await message.answer_animation(
                    animation=WELCOME_MEDIA_FILE_ID,
                    caption=text,
                    parse_mode="Markdown",
                    reply_markup=main_menu_keyboard(message.from_user.id)
                )
        except Exception as e:
            WELCOME_MEDIA_FILE_ID = None
            WELCOME_MEDIA_TYPE = None
            if os.path.exists(WELCOME_MEDIA_FILE):
                os.remove(WELCOME_MEDIA_FILE)
            save_all()
            await message.answer(
                text,
                parse_mode="Markdown",
                reply_markup=main_menu_keyboard(message.from_user.id)
            )
            await bot.send_message(ADMIN_ID, f"⚠️ Приветственное медиа сброшено из-за ошибки: {e}")
    else:
        await message.answer(
            text,
            parse_mode="Markdown",
            reply_markup=main_menu_keyboard(message.from_user.id)
        )

@dp.message(F.text == "ОТКРЫТЬ МЕНЮ")
async def open_menu_button(message: Message):
    global WELCOME_MEDIA_FILE_ID, WELCOME_MEDIA_TYPE
    if message.from_user.id in banned_users:
        await message.answer("❌ Вы забанены.")
        return
    text = "✨ **META SHOP** ✨\n\nГлавное меню:"
    if WELCOME_MEDIA_FILE_ID and WELCOME_MEDIA_TYPE:
        try:
            if WELCOME_MEDIA_TYPE == 'photo':
                await message.answer_photo(
                    photo=WELCOME_MEDIA_FILE_ID,
                    caption=text,
                    parse_mode="Markdown",
                    reply_markup=main_menu_keyboard(message.from_user.id)
                )
            elif WELCOME_MEDIA_TYPE == 'animation':
                await message.answer_animation(
                    animation=WELCOME_MEDIA_FILE_ID,
                    caption=text,
                    parse_mode="Markdown",
                    reply_markup=main_menu_keyboard(message.from_user.id)
                )
        except Exception as e:
            WELCOME_MEDIA_FILE_ID = None
            WELCOME_MEDIA_TYPE = None
            if os.path.exists(WELCOME_MEDIA_FILE):
                os.remove(WELCOME_MEDIA_FILE)
            save_all()
            await message.answer(
                text,
                parse_mode="Markdown",
                reply_markup=main_menu_keyboard(message.from_user.id)
            )
            await bot.send_message(ADMIN_ID, f"⚠️ Приветственное медиа сброшено из-за ошибки: {e}")
    else:
        await message.answer(
            text,
            parse_mode="Markdown",
            reply_markup=main_menu_keyboard(message.from_user.id)
        )

@dp.message(F.text == "/delmedia")
async def del_welcome_media(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("❌ Нет доступа.")
        return
    global WELCOME_MEDIA_FILE_ID, WELCOME_MEDIA_TYPE
    WELCOME_MEDIA_FILE_ID = None
    WELCOME_MEDIA_TYPE = None
    if os.path.exists(WELCOME_MEDIA_FILE):
        os.remove(WELCOME_MEDIA_FILE)
    save_all()
    await message.answer("✅ Приветственное медиа сброшено. Теперь бот будет отправлять только текст при /start.", reply_markup=get_open_menu_keyboard())

@dp.callback_query(F.data == "menu_buy")
async def menu_buy(call: CallbackQuery):
    if not DB_CATEGORIES:
        await safe_edit_message(call, "❌ Категорий нет", reply_markup=main_menu_keyboard(call.from_user.id))
        await call.answer()
        return
    buttons = []
    for cid, name in DB_CATEGORIES.items():
        buttons.append([InlineKeyboardButton(text=name, callback_data=f"cat:{cid}")])
    await safe_edit_message(call, "📦 Выберите категорию", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await call.answer()

@dp.callback_query(F.data == "menu_profile")
async def menu_profile(call: CallbackQuery):
    await show_profile(call, call.from_user.id, hide_buttons=False)

@dp.callback_query(F.data == "menu_stock")
async def menu_stock(call: CallbackQuery):
    if not DB_PRODUCTS:
        await safe_edit_message(call, "❌ Товаров нет", reply_markup=main_menu_keyboard(call.from_user.id))
        await call.answer()
        return
    text = ""
    total = 0
    for cat_id, products in DB_PRODUCTS.items():
        cat_name = DB_CATEGORIES.get(cat_id, "Категория")
        text += f"📦 {cat_name}\n\n"
        for prod in products:
            qty = len(prod["data"])
            total += qty
            text += f"➤ {prod['name']} • {prod['price']}$ • {qty} шт.\n"
        text += "\n"
    text += f"📊 Всего товаров: {total}"
    await safe_edit_message(call, text, reply_markup=main_menu_keyboard(call.from_user.id))
    await call.answer()

@dp.callback_query(F.data == "menu_support")
async def menu_support(call: CallbackQuery):
    await safe_edit_message(call, f"💬 Техническая поддержка: {support_contact}", reply_markup=main_menu_keyboard(call.from_user.id))
    await call.answer()

@dp.callback_query(F.data == "menu_ads")
async def menu_ads(call: CallbackQuery):
    await safe_edit_message(call, f"📢 По вопросам рекламы: {ads_contact}", reply_markup=main_menu_keyboard(call.from_user.id))
    await call.answer()

# =========================================================
# ПРОФИЛЬ (как на фото)
# =========================================================

async def show_profile(call: CallbackQuery, user_id, hide_buttons=False):
    data = users_data.get(str(user_id), {})
    balance = data.get("balance", 0.0)
    spent = data.get("total_spent", 0.0)
    text = (
        f"МОЙ ПРОФИЛЬ\n\n"
        f"ID: {user_id}\n"
        f"Ваша сумма заказов: {spent:.2f} $\n"
        f"Ваш баланс: {balance:.2f} $"
    )
    await safe_edit_message(call, text, parse_mode=None, reply_markup=profile_keyboard(hide_buttons))

@dp.callback_query(F.data == "profile_back")
async def profile_back(call: CallbackQuery):
    await safe_edit_message(call, "✨ **META SHOP** ✨\n\nГлавное меню:", parse_mode="Markdown", reply_markup=main_menu_keyboard(call.from_user.id))
    await call.answer()

@dp.callback_query(F.data == "profile_orders")
async def profile_orders(call: CallbackQuery):
    orders = users_data.get(str(call.from_user.id), {}).get("orders", [])
    if not orders:
        await call.answer("У вас ещё нет заказов.", show_alert=True)
        return
    text = "История заказов:\n\n"
    for i, o in enumerate(reversed(orders[-10:]), 1):
        text += f"{i}. {o['product_name']} – {o['price']}$\n   {o['date']}\n   {o['item'][:50]}...\n\n"
    await safe_edit_message(call, text, reply_markup=profile_keyboard())
    await call.answer()

@dp.callback_query(F.data == "profile_ref")
async def profile_ref(call: CallbackQuery):
    bot_me = await bot.get_me()
    bot_username = bot_me.username
    uid = call.from_user.id
    data = users_data.get(str(uid), {})
    text = (
        f"Реферальная система\n\n"
        f"💰 Заработано: {data.get('referral_earnings', 0):.2f}$\n"
        f"👥 Приглашено: {len(data.get('referrals', []))}\n\n"
        f"🔗 Ваша ссылка:\n"
        f"https://t.me/{bot_username}?start=ref_{uid}\n\n"
        f"Вы получаете 5% от суммы каждой покупки приглашённого пользователя."
    )
    await safe_edit_message(call, text, parse_mode=None, reply_markup=ref_system_keyboard())
    await call.answer()

@dp.callback_query(F.data == "ref_history")
async def ref_history(call: CallbackQuery):
    history = users_data.get(str(call.from_user.id), {}).get("referral_history", [])
    if not history:
        await call.answer("История начислений пуста.", show_alert=True)
        return
    text = "История реферальных начислений\n\n"
    for item in reversed(history[-15:]):
        text += f"+ {item['amount']:.2f}$ от пользователя {item['from_user']} ({item['date']})\n"
    await safe_edit_message(call, text, reply_markup=ref_system_keyboard())
    await call.answer()

@dp.callback_query(F.data == "ref_list")
async def ref_list(call: CallbackQuery):
    referrals = users_data.get(str(call.from_user.id), {}).get("referrals", [])
    if not referrals:
        await call.answer("У вас пока нет приглашённых пользователей.", show_alert=True)
        return
    text = "Ваши рефералы (ID):\n\n"
    for ref_id in referrals:
        text += f"• {ref_id}\n"
    await safe_edit_message(call, text, reply_markup=ref_system_keyboard())
    await call.answer()

@dp.callback_query(F.data == "ref_link")
async def ref_link(call: CallbackQuery):
    bot_me = await bot.get_me()
    bot_username = bot_me.username
    uid = call.from_user.id
    link = f"https://t.me/{bot_username}?start=ref_{uid}"
    await safe_edit_message(call, f"Ваша реферальная ссылка:\n`{link}`", parse_mode="Markdown", reply_markup=ref_system_keyboard())
    await call.answer()

@dp.callback_query(F.data == "ref_top")
async def ref_top(call: CallbackQuery):
    top = []
    for uid_str, data in users_data.items():
        earnings = data.get("referral_earnings", 0)
        if earnings > 0:
            try:
                uid = int(uid_str)
            except:
                continue
            top.append((uid, earnings))
    top.sort(key=lambda x: x[1], reverse=True)
    top10 = top[:10]
    if not top10:
        await call.answer("Топ рефереров пока пуст.", show_alert=True)
        return
    text = "Топ 10 рефереров\n\n"
    for i, (uid, earnings) in enumerate(top10, 1):
        text += f"{i}. ID {uid} – заработал {earnings:.2f}$\n"
    await safe_edit_message(call, text, reply_markup=ref_system_keyboard())
    await call.answer()

@dp.callback_query(F.data == "profile_transfer")
async def profile_transfer(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Введите ID пользователя для перевода:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(ProfileStates.waiting_transfer_user)
    await call.answer()

@dp.message(ProfileStates.waiting_transfer_user)
async def transfer_get_user(message: Message, state: FSMContext):
    try:
        target = int(message.text.strip())
    except:
        await message.answer("❌ ID должен быть числом.", reply_markup=get_open_menu_keyboard())
        await state.clear()
        return
    if target == message.from_user.id:
        await message.answer("❌ Нельзя перевести самому себе.", reply_markup=get_open_menu_keyboard())
        await state.clear()
        return
    if str(target) not in users_data:
        await message.answer("❌ Пользователь не найден.", reply_markup=get_open_menu_keyboard())
        await state.clear()
        return
    await state.update_data(transfer_target=target)
    await message.answer("Введите сумму перевода (в USD):", reply_markup=ReplyKeyboardRemove())
    await state.set_state(ProfileStates.waiting_transfer_amount)

@dp.message(ProfileStates.waiting_transfer_amount)
async def transfer_get_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text.strip())
        if amount <= 0:
            raise ValueError
    except:
        await message.answer("❌ Введите положительное число.", reply_markup=get_open_menu_keyboard())
        return
    uid = message.from_user.id
    balance = users_data.get(str(uid), {}).get("balance", 0.0)
    if balance < amount:
        await message.answer(f"❌ Недостаточно средств. Баланс: {balance:.2f}$", reply_markup=get_open_menu_keyboard())
        await state.clear()
        return
    data = await state.get_data()
    target = data["transfer_target"]
    users_data[str(uid)]["balance"] -= amount
    users_data[str(target)]["balance"] += amount
    save_all()
    await message.answer(f"✅ Переведено {amount:.2f}$ пользователю {target}", reply_markup=get_open_menu_keyboard())
    try:
        await bot.send_message(target, f"💰 Получен перевод {amount:.2f}$ от {uid}")
    except:
        pass
    await state.clear()

@dp.callback_query(F.data == "profile_promo")
async def promo_enter(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Введите промокод:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(ProfileStates.waiting_promocode)
    await call.answer()

@dp.message(ProfileStates.waiting_promocode)
async def apply_promo(message: Message, state: FSMContext):
    code = message.text.strip().upper()
    if code not in promocodes:
        await message.answer("❌ Неверный промокод.", reply_markup=get_open_menu_keyboard())
        await state.clear()
        return
    info = promocodes[code]
    if info.get("max_uses") and info.get("uses", 0) >= info["max_uses"]:
        await message.answer("❌ Промокод исчерпан.", reply_markup=get_open_menu_keyboard())
        await state.clear()
        return
    uid = str(message.from_user.id)
    if "activated_by" in info and uid in info["activated_by"]:
        await message.answer("❌ Вы уже активировали этот промокод.", reply_markup=get_open_menu_keyboard())
        await state.clear()
        return
    if info.get("bonus_amount", 0) > 0:
        users_data[uid]["balance"] += info["bonus_amount"]
        await message.answer(f"✅ Получено {info['bonus_amount']}$ на баланс!", reply_markup=get_open_menu_keyboard())
    if info.get("discount_percent", 0) > 0:
        users_data[uid]["active_discount"] = info["discount_percent"]
        await message.answer(f"✅ Активирована скидка {info['discount_percent']}% на следующую покупку!", reply_markup=get_open_menu_keyboard())
    promocodes[code]["uses"] = promocodes[code].get("uses", 0) + 1
    promocodes[code].setdefault("activated_by", []).append(uid)
    save_all()
    await state.clear()

@dp.callback_query(F.data == "profile_deposit")
async def deposit_menu(call: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="10$", callback_data="deposit_10"),
         InlineKeyboardButton(text="25$", callback_data="deposit_25"),
         InlineKeyboardButton(text="50$", callback_data="deposit_50")],
        [InlineKeyboardButton(text="100$", callback_data="deposit_100"),
         InlineKeyboardButton(text="Другая сумма", callback_data="deposit_custom")]
    ])
    await safe_edit_message(call, "Выберите сумму пополнения:", reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data.startswith("deposit_"))
async def process_deposit(call: CallbackQuery, state: FSMContext):
    action = call.data.split("_")[1]
    if action == "custom":
        await call.message.answer("Введите сумму (минимум 1$):", reply_markup=ReplyKeyboardRemove())
        await state.set_state(ProfileStates.waiting_deposit_custom)
        await call.answer()
        return
    amount = float(action)
    if amount < 1:
        await call.answer("Минимум 1$", show_alert=True)
        return
    invoice = await create_deposit_invoice(call.from_user.id, amount)
    if not invoice:
        await call.message.answer("❌ Ошибка создания счёта", reply_markup=get_open_menu_keyboard())
        return
    inv_id = invoice["invoice_id"]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💳 Оплатить", url=invoice["bot_invoice_url"])]])
    await call.message.answer(f"💰 Счёт на {amount}$ создан. После оплаты баланс пополнится автоматически.", reply_markup=kb)
    asyncio.create_task(check_deposit(call.from_user.id, inv_id, amount, call.message.chat.id))
    await call.answer()

@dp.message(ProfileStates.waiting_deposit_custom)
async def deposit_custom_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text.strip())
        if amount < 1:
            raise ValueError
    except:
        await message.answer("❌ Введите число ≥1", reply_markup=get_open_menu_keyboard())
        return
    invoice = await create_deposit_invoice(message.from_user.id, amount)
    if not invoice:
        await message.answer("❌ Ошибка создания счёта", reply_markup=get_open_menu_keyboard())
        await state.clear()
        return
    inv_id = invoice["invoice_id"]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💳 Оплатить", url=invoice["bot_invoice_url"])]])
    await message.answer(f"💰 Счёт на {amount}$ создан.", reply_markup=kb)
    asyncio.create_task(check_deposit(message.from_user.id, inv_id, amount, message.chat.id))
    await state.clear()

async def check_deposit(user_id, invoice_id, amount, chat_id):
    await asyncio.sleep(10)
    if await check_invoice(invoice_id):
        uid = str(user_id)
        users_data[uid]["balance"] += amount
        users_data[uid]["deposits"].append({"amount": amount, "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "invoice_id": invoice_id})
        save_all()
        await bot.send_message(chat_id, f"✅ Баланс пополнен на {amount}$!")
        try:
            user_info = await bot.get_chat(user_id)
            nick = f"@{user_info.username}" if user_info.username else str(user_id)
        except:
            nick = str(user_id)
        admin_text = (
            f"🤖 **ПОПОЛНЕНИЕ БАЛАНСА**\n"
            f"👤 {nick}\n"
            f"💵 {amount}$\n"
            f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        if NOTIFICATION_MEDIA_FILE_ID and NOTIFICATION_MEDIA_TYPE:
            if NOTIFICATION_MEDIA_TYPE == 'photo':
                await bot.send_photo(ADMIN_ID, NOTIFICATION_MEDIA_FILE_ID, caption=admin_text, parse_mode="Markdown")
            elif NOTIFICATION_MEDIA_TYPE == 'animation':
                await bot.send_animation(ADMIN_ID, NOTIFICATION_MEDIA_FILE_ID, caption=admin_text, parse_mode="Markdown")
        else:
            await bot.send_message(ADMIN_ID, admin_text, parse_mode="Markdown")
    else:
        await bot.send_message(chat_id, "⏳ Если вы оплатили, баланс зачислится автоматически в течение нескольких минут.")

@dp.callback_query(F.data == "profile_deposits_history")
async def deposits_history(call: CallbackQuery):
    deposits = users_data.get(str(call.from_user.id), {}).get("deposits", [])
    if not deposits:
        await call.answer("История пополнений пуста", show_alert=True)
        return
    text = "История пополнений:\n\n"
    for d in reversed(deposits[-10:]):
        text += f"{d['amount']}$ – {d['date']}\n"
    await safe_edit_message(call, text, reply_markup=profile_keyboard())
    await call.answer()

# =========================================================
# ПОКУПКА ТОВАРА
# =========================================================

@dp.callback_query(F.data.startswith("cat:"))
async def show_products(call: CallbackQuery):
    cat_id = call.data.split(":")[1]
    prods = DB_PRODUCTS.get(cat_id, [])
    if not prods:
        await call.answer("❌ Товаров нет")
        return
    buttons = []
    for idx, p in enumerate(prods):
        qty = len(p["data"])
        buttons.append([InlineKeyboardButton(text=f"{p['name']} • {p['price']}$ • {qty} шт.", callback_data=f"product:{cat_id}:{idx}")])
    await safe_edit_message(call, "📦 Выберите товар", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await call.answer()

@dp.callback_query(F.data.startswith("product:"))
async def product_card(call: CallbackQuery, state: FSMContext):
    _, cat_id, idx = call.data.split(":")
    idx = int(idx)
    prod = DB_PRODUCTS[cat_id][idx]
    await state.update_data(
        cat_id=cat_id,
        product_index=idx,
        price=prod["price"],
        product_name=prod["name"]
    )
    text = f"📦 {prod['name']}\n\n💰 Цена: {prod['price']}$\n📊 Наличие: {len(prod['data'])} шт.\n\n📝 {prod['descr']}\n\nВыберите способ оплаты:"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Использовать баланс", callback_data="buy_balance")],
        [InlineKeyboardButton(text="💸 Оплатить через CryptoBot", callback_data="buy_crypto")]
    ])
    await call.message.delete()
    await bot.send_photo(call.message.chat.id, photo=prod["photo"], caption=text, reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "buy_balance")
async def buy_with_balance_start(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data:
        await call.message.answer("❌ Ошибка: выберите товар заново.", reply_markup=get_open_menu_keyboard())
        await call.answer()
        return
    cat_id = data["cat_id"]
    idx = data["product_index"]
    prod = DB_PRODUCTS[cat_id][idx]
    price = data["price"]
    user_balance = users_data.get(str(call.from_user.id), {}).get("balance", 0.0)
    if user_balance < price:
        await call.message.answer(f"❌ Недостаточно средств на балансе. Ваш баланс: {user_balance:.2f}$", reply_markup=get_open_menu_keyboard())
        await call.answer()
        return
    if not prod["data"]:
        await call.message.answer("❌ Товара нет в наличии.", reply_markup=get_open_menu_keyboard())
        await call.answer()
        return
    await state.update_data(buy_method="balance")
    await call.message.answer("✍️ Введите количество товара (целое число):", reply_markup=ReplyKeyboardRemove())
    await state.set_state(ProfileStates.waiting_quantity)
    await call.answer()

@dp.callback_query(F.data == "buy_crypto")
async def buy_with_crypto_start(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data:
        await call.message.answer("❌ Ошибка: выберите товар заново.", reply_markup=get_open_menu_keyboard())
        await call.answer()
        return
    cat_id = data["cat_id"]
    idx = data["product_index"]
    prod = DB_PRODUCTS[cat_id][idx]
    if not prod["data"]:
        await call.message.answer("❌ Товара нет в наличии.", reply_markup=get_open_menu_keyboard())
        await call.answer()
        return
    await state.update_data(buy_method="crypto")
    await call.message.answer("✍️ Введите количество товара (целое число):", reply_markup=ReplyKeyboardRemove())
    await state.set_state(ProfileStates.waiting_quantity)
    await call.answer()

@dp.message(ProfileStates.waiting_quantity)
async def process_quantity(message: Message, state: FSMContext):
    try:
        quantity = int(message.text.strip())
        if quantity <= 0:
            raise ValueError
    except:
        await message.answer("❌ Введите целое положительное число.", reply_markup=get_open_menu_keyboard())
        return

    data = await state.get_data()
    buy_method = data.get("buy_method")
    cat_id = data["cat_id"]
    idx = data["product_index"]
    prod = DB_PRODUCTS[cat_id][idx]
    if quantity > len(prod["data"]):
        await message.answer(f"❌ Недостаточно товара. Доступно: {len(prod['data'])} шт.", reply_markup=get_open_menu_keyboard())
        await state.clear()
        return

    total_amount = data["price"] * quantity

    if buy_method == "balance":
        user_id = message.from_user.id
        user_balance = users_data.get(str(user_id), {}).get("balance", 0.0)
        if user_balance < total_amount:
            await message.answer(f"❌ Недостаточно средств. Баланс: {user_balance:.2f}$, требуется: {total_amount:.2f}$", reply_markup=get_open_menu_keyboard())
            await state.clear()
            return
        users_data[str(user_id)]["balance"] -= total_amount
        users_data[str(user_id)]["total_spent"] += total_amount
        purchased_items = []
        for _ in range(quantity):
            item = prod["data"].pop(0)
            purchased_items.append(item)
        for item in purchased_items:
            users_data[str(user_id)]["orders"].append({
                "product_name": data["product_name"],
                "price": data["price"],
                "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "item": item
            })
        referrer_id = users_data[str(user_id)].get("referrer")
        if referrer_id and str(referrer_id) in users_data:
            ref_amount = total_amount * 0.05
            if ref_amount > 0:
                users_data[str(referrer_id)]["balance"] += ref_amount
                users_data[str(referrer_id)]["referral_earnings"] += ref_amount
                users_data[str(referrer_id)].setdefault("referral_history", []).append({
                    "amount": ref_amount,
                    "from_user": user_id,
                    "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })
                try:
                    await bot.send_message(referrer_id, f"🎉 Реферальное начисление! Ваш реферал {user_id} совершил покупку на {total_amount}$. Вы получили +{ref_amount:.2f}$.")
                except:
                    pass
        save_all()
        items_text = "\n".join([f"`{item}`" for item in purchased_items])
        await message.answer(f"✅ Покупка успешна! С баланса списано {total_amount:.2f}$.\n\n📦 Ваш(и) товар(ы):\n{items_text}", parse_mode="Markdown", reply_markup=get_open_menu_keyboard())
        try:
            user_info = await bot.get_chat(user_id)
            nick = f"@{user_info.username}" if user_info.username else str(user_id)
        except:
            nick = str(user_id)
        admin_text = (
            f"🤖 **ПРОДАЖА (БАЛАНС)**\n"
            f"👤 {nick}\n"
            f"📦 {data['product_name']} x{quantity}\n"
            f"💵 {total_amount}$\n"
            f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        if NOTIFICATION_MEDIA_FILE_ID and NOTIFICATION_MEDIA_TYPE:
            if NOTIFICATION_MEDIA_TYPE == 'photo':
                await bot.send_photo(ADMIN_ID, NOTIFICATION_MEDIA_FILE_ID, caption=admin_text, parse_mode="Markdown")
            elif NOTIFICATION_MEDIA_TYPE == 'animation':
                await bot.send_animation(ADMIN_ID, NOTIFICATION_MEDIA_FILE_ID, caption=admin_text, parse_mode="Markdown")
        else:
            await bot.send_message(ADMIN_ID, admin_text, parse_mode="Markdown")
        await state.clear()

    else:  # crypto
        description = f"Оплата товара {data['product_name']} x{quantity} для пользователя {message.from_user.id}"
        invoice = await create_payment_invoice(message.from_user.id, total_amount, description)
        if not invoice:
            await message.answer("❌ Ошибка создания счёта. Попробуйте позже.", reply_markup=get_open_menu_keyboard())
            await state.clear()
            return
        inv_id = invoice["invoice_id"]
        pending_payments[inv_id] = {
            "user_id": message.from_user.id,
            "cat_id": cat_id,
            "product_index": idx,
            "quantity": quantity,
            "total_amount": total_amount,
            "chat_id": message.chat.id,
            "product_name": data["product_name"],
            "price": data["price"]
        }
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💳 Оплатить", url=invoice["bot_invoice_url"])]])
        await message.answer(f"💰 Счёт на {total_amount:.2f}$ создан. Оплатите его, чтобы получить товар.", reply_markup=kb)
        await state.clear()
        asyncio.create_task(check_payment(inv_id))

async def check_payment(invoice_id: str):
    await asyncio.sleep(10)
    for _ in range(90):
        if await check_invoice(invoice_id):
            await process_successful_payment(invoice_id)
            return
        await asyncio.sleep(10)
    if invoice_id in pending_payments:
        data = pending_payments.pop(invoice_id)
        await bot.send_message(data["chat_id"], "⏳ Если вы оплатили, товар будет выдан автоматически в течение нескольких минут.")

async def process_successful_payment(invoice_id: str):
    if invoice_id not in pending_payments:
        return
    data = pending_payments.pop(invoice_id)
    user_id = data["user_id"]
    cat_id = data["cat_id"]
    idx = data["product_index"]
    quantity = data["quantity"]
    total_amount = data["total_amount"]
    chat_id = data["chat_id"]
    product_name = data["product_name"]
    price = data["price"]

    if cat_id not in DB_PRODUCTS or idx >= len(DB_PRODUCTS[cat_id]):
        await bot.send_message(chat_id, "❌ Ошибка: товар был удалён во время оплаты. Администратор свяжется с вами для возврата.")
        await bot.send_message(ADMIN_ID, f"⚠️ Ошибка оплаты: товар удалён. invoice_id={invoice_id}, user={user_id}")
        return
    prod = DB_PRODUCTS[cat_id][idx]
    if quantity > len(prod["data"]):
        await bot.send_message(chat_id, f"❌ К сожалению, за время оплаты товар частично разобрали. Доступно только {len(prod['data'])} шт. Администратор свяжется с вами для возврата.")
        await bot.send_message(ADMIN_ID, f"⚠️ Недостаточно товара после оплаты: invoice_id={invoice_id}, user={user_id}, нужно {quantity}, есть {len(prod['data'])}")
        return

    purchased_items = []
    for _ in range(quantity):
        item = prod["data"].pop(0)
        purchased_items.append(item)

    user_data = users_data[str(user_id)]
    user_data["total_spent"] += total_amount
    for item in purchased_items:
        user_data["orders"].append({
            "product_name": product_name,
            "price": price,
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "item": item
        })

    referrer_id = user_data.get("referrer")
    if referrer_id and str(referrer_id) in users_data:
        ref_amount = total_amount * 0.05
        if ref_amount > 0:
            users_data[str(referrer_id)]["balance"] += ref_amount
            users_data[str(referrer_id)]["referral_earnings"] += ref_amount
            users_data[str(referrer_id)].setdefault("referral_history", []).append({
                "amount": ref_amount,
                "from_user": user_id,
                "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            })
            try:
                await bot.send_message(referrer_id, f"🎉 Реферальное начисление! Ваш реферал {user_id} совершил покупку на {total_amount}$. Вы получили +{ref_amount:.2f}$.")
            except:
                pass
    save_all()

    items_text = "\n".join([f"`{item}`" for item in purchased_items])
    await bot.send_message(chat_id, f"✅ Оплата получена! Спасибо за покупку.\n\n📦 Ваш(и) товар(ы):\n{items_text}", parse_mode="Markdown", reply_markup=get_open_menu_keyboard())

    try:
        user_info = await bot.get_chat(user_id)
        nick = f"@{user_info.username}" if user_info.username else str(user_id)
    except:
        nick = str(user_id)
    admin_text = (
        f"🤖 **ПРОДАЖА (КРИПТО)**\n"
        f"👤 {nick}\n"
        f"📦 {product_name} x{quantity}\n"
        f"💵 {total_amount}$\n"
        f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )
    if NOTIFICATION_MEDIA_FILE_ID and NOTIFICATION_MEDIA_TYPE:
        if NOTIFICATION_MEDIA_TYPE == 'photo':
            await bot.send_photo(ADMIN_ID, NOTIFICATION_MEDIA_FILE_ID, caption=admin_text, parse_mode="Markdown")
        elif NOTIFICATION_MEDIA_TYPE == 'animation':
            await bot.send_animation(ADMIN_ID, NOTIFICATION_MEDIA_FILE_ID, caption=admin_text, parse_mode="Markdown")
    else:
        await bot.send_message(ADMIN_ID, admin_text, parse_mode="Markdown")

# =========================================================
# АДМИНКА
# =========================================================

@dp.callback_query(F.data == "admin_panel")
async def admin_panel_callback(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Доступ запрещён", show_alert=True)
        return
    await safe_edit_message(call, "⚙️ Админ панель. Выберите действие:", reply_markup=admin_main_keyboard())
    await call.answer()

@dp.callback_query(F.data == "admin_back_to_main")
async def admin_back_to_main(call: CallbackQuery):
    await safe_edit_message(call, "✨ **META SHOP** ✨\n\nГлавное меню:", parse_mode="Markdown", reply_markup=main_menu_keyboard(call.from_user.id))
    await call.answer()

@dp.callback_query(F.data == "admin_contacts")
async def admin_contacts_menu(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Доступ запрещён", show_alert=True)
        return
    text = f"📞 Текущие контакты:\n\nПоддержка: {support_contact}\nРеклама: {ads_contact}"
    await safe_edit_message(call, text, reply_markup=contacts_settings_keyboard())
    await call.answer()

@dp.callback_query(F.data == "edit_support")
async def edit_support(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Доступ запрещён", show_alert=True)
        return
    await call.message.answer("Введите новый контакт для поддержки (например, @username):", reply_markup=ReplyKeyboardRemove())
    await state.update_data(contact_type="support")
    await state.set_state(AdminStates.waiting_new_contact)
    await call.answer()

@dp.callback_query(F.data == "edit_ads")
async def edit_ads(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Доступ запрещён", show_alert=True)
        return
    await call.message.answer("Введите новый контакт для рекламы (например, @username):", reply_markup=ReplyKeyboardRemove())
    await state.update_data(contact_type="ads")
    await state.set_state(AdminStates.waiting_new_contact)
    await call.answer()

@dp.message(AdminStates.waiting_new_contact)
async def save_new_contact(message: Message, state: FSMContext):
    global support_contact, ads_contact
    new_contact = message.text.strip()
    if not new_contact.startswith("@"):
        new_contact = "@" + new_contact
    data = await state.get_data()
    if data["contact_type"] == "support":
        support_contact = new_contact
        await message.answer(f"✅ Контакт поддержки изменён на {support_contact}")
    else:
        ads_contact = new_contact
        await message.answer(f"✅ Контакт рекламы изменён на {ads_contact}")
    save_settings()
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "admin_stats")
async def admin_stats(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Доступ запрещён", show_alert=True)
        return
    total_users = len(users)
    total_deposits_sum = 0.0
    for uid, data in users_data.items():
        for dep in data.get("deposits", []):
            total_deposits_sum += dep["amount"]
    text = (
        f"📊 СТАТИСТИКА\n\n"
        f"👥 Всего пользователей: {total_users}\n"
        f"🚫 Забанено: {len(banned_users)}\n"
        f"💰 Общая сумма пополнений: {total_deposits_sum:.2f}$"
    )
    await safe_edit_message(call, text, reply_markup=admin_main_keyboard())
    await call.answer()

@dp.callback_query(F.data == "admin_user_editor")
async def admin_user_editor(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Доступ запрещён", show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Найти пользователя", callback_data="admin_find_user")],
        [InlineKeyboardButton(text="📋 Список всех ID", callback_data="admin_list_users")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_panel")]
    ])
    await safe_edit_message(call, "👥 Редактор пользователей\nВыберите действие:", reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "admin_find_user")
async def admin_find_user(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Введите ID пользователя:")
    await state.set_state(AdminStates.waiting_user_id)
    await call.answer()

@dp.message(AdminStates.waiting_user_id)
async def process_find_user(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
    except:
        await message.answer("❌ ID должен быть числом.", reply_markup=get_open_menu_keyboard())
        return
    if str(uid) not in users_data:
        await message.answer("❌ Пользователь не найден.", reply_markup=get_open_menu_keyboard())
        await state.clear()
        return
    data = users_data[str(uid)]
    is_banned = uid in banned_users
    orders_count = len(data.get("orders", []))
    deposits_count = len(data.get("deposits", []))
    text = (
        f"👤 Пользователь {uid}\n"
        f"💰 Баланс: {data['balance']:.2f}$\n"
        f"💸 Сумма заказов: {data['total_spent']:.2f}$\n"
        f"📦 Заказов: {orders_count}\n"
        f"💳 Пополнений: {deposits_count}\n"
        f"🚫 Статус: {'❌ Забанен' if is_banned else '✅ Активен'}\n"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить баланс", callback_data=f"admin_add_balance:{uid}"),
         InlineKeyboardButton(text="➖ Вычесть баланс", callback_data=f"admin_sub_balance:{uid}")],
        [InlineKeyboardButton(text="🔨 Добавить фейк-заказ", callback_data=f"admin_fake_order:{uid}")],
        [InlineKeyboardButton(text="⛔ Забанить" if not is_banned else "✅ Разбанить", callback_data=f"admin_ban:{uid}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_user_editor")]
    ])
    await message.answer(text, reply_markup=kb)
    await state.clear()

@dp.callback_query(F.data.startswith("admin_add_balance:"))
async def admin_add_balance(call: CallbackQuery, state: FSMContext):
    uid = int(call.data.split(":")[1])
    await state.update_data(edit_user_id=uid, edit_action="add")
    await call.message.answer("Введите сумму для начисления (в USD):")
    await state.set_state(AdminStates.waiting_edit_balance)
    await call.answer()

@dp.callback_query(F.data.startswith("admin_sub_balance:"))
async def admin_sub_balance(call: CallbackQuery, state: FSMContext):
    uid = int(call.data.split(":")[1])
    await state.update_data(edit_user_id=uid, edit_action="sub")
    await call.message.answer("Введите сумму для списания (в USD):")
    await state.set_state(AdminStates.waiting_edit_balance)
    await call.answer()

@dp.message(AdminStates.waiting_edit_balance)
async def process_edit_balance(message: Message, state: FSMContext):
    try:
        amount = float(message.text.strip())
        if amount <= 0:
            raise ValueError
    except:
        await message.answer("❌ Введите положительное число.", reply_markup=get_open_menu_keyboard())
        return
    data = await state.get_data()
    uid = data["edit_user_id"]
    action = data["edit_action"]
    if action == "add":
        users_data[str(uid)]["balance"] += amount
        await message.answer(f"✅ Начислено {amount:.2f}$ пользователю {uid}. Новый баланс: {users_data[str(uid)]['balance']:.2f}$")
    else:
        if users_data[str(uid)]["balance"] < amount:
            await message.answer(f"❌ Недостаточно средств. Баланс: {users_data[str(uid)]['balance']:.2f}$", reply_markup=get_open_menu_keyboard())
            await state.clear()
            return
        users_data[str(uid)]["balance"] -= amount
        await message.answer(f"✅ Списано {amount:.2f}$ у пользователя {uid}. Новый баланс: {users_data[str(uid)]['balance']:.2f}$")
    save_all()
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data.startswith("admin_ban:"))
async def admin_ban_user(call: CallbackQuery):
    uid = int(call.data.split(":")[1])
    if uid in banned_users:
        banned_users.remove(uid)
        await call.answer(f"✅ Пользователь {uid} разбанен", show_alert=True)
    else:
        banned_users.add(uid)
        await call.answer(f"⛔ Пользователь {uid} забанен", show_alert=True)
    save_all()
    await admin_user_editor(call, None)

@dp.callback_query(F.data.startswith("admin_fake_order:"))
async def admin_fake_order_start(call: CallbackQuery, state: FSMContext):
    uid = int(call.data.split(":")[1])
    await state.update_data(fake_user_id=uid)
    await call.message.answer("Введите название товара для фейк-заказа:")
    await state.set_state(AdminStates.waiting_fake_order_name)
    await call.answer()

@dp.message(AdminStates.waiting_fake_order_name)
async def fake_order_name(message: Message, state: FSMContext):
    await state.update_data(fake_product_name=message.text)
    await message.answer("Введите цену товара (в USD):")
    await state.set_state(AdminStates.waiting_fake_order_price)

@dp.message(AdminStates.waiting_fake_order_price)
async def fake_order_price(message: Message, state: FSMContext):
    try:
        price = float(message.text.strip())
        if price <= 0:
            raise ValueError
    except:
        await message.answer("❌ Введите положительное число.")
        return
    await state.update_data(fake_price=price)
    await message.answer("Введите дату заказа в формате YYYY-MM-DD HH:MM:SS (или /skip для текущей даты):")
    await state.set_state(AdminStates.waiting_fake_order_date)

@dp.message(AdminStates.waiting_fake_order_date)
async def fake_order_date(message: Message, state: FSMContext):
    if message.text.strip() == "/skip":
        order_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    else:
        try:
            datetime.strptime(message.text.strip(), "%Y-%m-%d %H:%M:%S")
            order_date = message.text.strip()
        except:
            await message.answer("❌ Неверный формат. Используйте YYYY-MM-DD HH:MM:SS или /skip")
            return
    await state.update_data(fake_date=order_date)
    await message.answer("Введите данные товара (то, что получит пользователь):")
    await state.set_state(AdminStates.waiting_fake_order_data)

@dp.message(AdminStates.waiting_fake_order_data)
async def fake_order_data(message: Message, state: FSMContext):
    await state.update_data(fake_item=message.text)
    await message.answer("Отправьте документ к заказу (необязательно) или /skip:")
    await state.set_state(AdminStates.waiting_fake_order_doc)

@dp.message(AdminStates.waiting_fake_order_doc, F.document)
async def fake_order_doc(message: Message, state: FSMContext):
    doc_id = message.document.file_id
    await state.update_data(fake_doc=doc_id)
    await finalize_fake_order(message, state)

@dp.message(AdminStates.waiting_fake_order_doc, F.text == "/skip")
async def fake_order_skip_doc(message: Message, state: FSMContext):
    await state.update_data(fake_doc=None)
    await finalize_fake_order(message, state)

async def finalize_fake_order(message: Message, state: FSMContext):
    data = await state.get_data()
    uid = data["fake_user_id"]
    product_name = data["fake_product_name"]
    price = data["fake_price"]
    order_date = data["fake_date"]
    item_data = data["fake_item"]
    doc_id = data.get("fake_doc")

    order = {
        "product_name": product_name,
        "price": price,
        "date": order_date,
        "item": item_data
    }
    if doc_id:
        order["doc"] = doc_id
    users_data[str(uid)]["orders"].append(order)
    users_data[str(uid)]["total_spent"] += price
    save_all()

    await message.answer(f"✅ Фейк-заказ добавлен пользователю {uid}\nТовар: {product_name}\nЦена: {price}$\nДата: {order_date}", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "admin_list_users")
async def admin_list_users(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        return
    ids_list = list(users)
    if not ids_list:
        text = "Нет пользователей."
    else:
        text = "Список ID пользователей:\n" + "\n".join(str(uid) for uid in ids_list)
    await safe_edit_message(call, text, reply_markup=admin_main_keyboard())
    await call.answer()

@dp.callback_query(F.data == "admin_categories")
async def admin_categories(call: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="➕ Добавить категорию", callback_data="add_category")]])
    await safe_edit_message(call, "📂 Управление категориями", reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "add_category")
async def add_category(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Введите название категории", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.adding_category)
    await call.answer()

@dp.message(AdminStates.adding_category)
async def save_category(message: Message, state: FSMContext):
    global cat_counter
    cat_counter += 1
    cid = f"cat_{cat_counter}"
    DB_CATEGORIES[cid] = message.text
    DB_PRODUCTS[cid] = []
    save_all()
    await message.answer(f"✅ Категория {message.text} создана", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "admin_edit_categories")
async def category_editor(call: CallbackQuery):
    if not DB_CATEGORIES:
        await safe_edit_message(call, "❌ Категорий нет", reply_markup=admin_main_keyboard())
        await call.answer()
        return
    buttons = [[InlineKeyboardButton(text=name, callback_data=f"editcat_menu:{cid}")] for cid, name in DB_CATEGORIES.items()]
    await safe_edit_message(call, "📁 Выберите категорию", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await call.answer()

@dp.callback_query(F.data.startswith("editcat_menu:"))
async def edit_category_menu(call: CallbackQuery):
    cid = call.data.split(":")[1]
    name = DB_CATEGORIES[cid]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить название", callback_data=f"editcat_name:{cid}")],
        [InlineKeyboardButton(text="❌ Удалить категорию", callback_data=f"editcat_del:{cid}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_edit_categories")]
    ])
    await safe_edit_message(call, f"📁 {name}", reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data.startswith("editcat_name:"))
async def edit_category_name(call: CallbackQuery, state: FSMContext):
    cid = call.data.split(":")[1]
    await state.update_data(editing_cat_id=cid)
    await call.message.answer("Введите новое название", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.editing_category_name)
    await call.answer()

@dp.message(AdminStates.editing_category_name)
async def save_category_name(message: Message, state: FSMContext):
    data = await state.get_data()
    cid = data["editing_cat_id"]
    DB_CATEGORIES[cid] = message.text
    save_all()
    await message.answer("✅ Название изменено", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data.startswith("editcat_del:"))
async def delete_category(call: CallbackQuery):
    cid = call.data.split(":")[1]
    if cid in DB_CATEGORIES:
        del DB_CATEGORIES[cid]
    if cid in DB_PRODUCTS:
        del DB_PRODUCTS[cid]
    save_all()
    await safe_edit_message(call, "✅ Категория удалена", reply_markup=admin_main_keyboard())
    await call.answer()

@dp.callback_query(F.data == "admin_add_product")
async def add_product_admin(call: CallbackQuery, state: FSMContext):
    if not DB_CATEGORIES:
        await safe_edit_message(call, "❌ Сначала создайте категорию", reply_markup=admin_main_keyboard())
        await call.answer()
        return
    buttons = [[InlineKeyboardButton(text=name, callback_data=f"addproduct:{cid}")] for cid, name in DB_CATEGORIES.items()]
    await safe_edit_message(call, "Выберите категорию", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await call.answer()

@dp.callback_query(F.data.startswith("addproduct:"))
async def add_product_category(call: CallbackQuery, state: FSMContext):
    cid = call.data.split(":")[1]
    await state.update_data(selected_category=cid)
    await call.message.answer("Введите название товара", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.entering_prod_name)
    await call.answer()

@dp.message(AdminStates.entering_prod_name)
async def product_name(message: Message, state: FSMContext):
    await state.update_data(product_name=message.text)
    await message.answer("Введите цену", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.entering_prod_price)

@dp.message(AdminStates.entering_prod_price)
async def product_price(message: Message, state: FSMContext):
    try:
        price = float(message.text)
    except:
        await message.answer("Введите число", reply_markup=ReplyKeyboardRemove())
        return
    await state.update_data(product_price=price)
    await message.answer("Введите описание", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.entering_prod_descr)

@dp.message(AdminStates.entering_prod_descr)
async def product_descr(message: Message, state: FSMContext):
    await state.update_data(product_descr=message.text)
    await message.answer("Отправьте фото товара", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.entering_prod_photo)

@dp.message(AdminStates.entering_prod_photo, F.photo)
async def product_photo(message: Message, state: FSMContext):
    photo_id = message.photo[-1].file_id
    await state.update_data(product_photo=photo_id)
    await message.answer("Отправьте товары построчно или текстовым документом (.txt):", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.entering_prod_data)

@dp.message(AdminStates.entering_prod_data, F.document)
async def product_data_doc(message: Message, state: FSMContext):
    file_id = message.document.file_id
    file = await bot.get_file(file_id)
    file_path = file.file_path
    downloaded = await bot.download_file(file_path)
    content = downloaded.read().decode('utf-8')
    items = [line.strip() for line in content.split("\n") if line.strip()]
    await state.update_data(product_data=items)
    await message.answer("Отправьте документ к товару (необязательно) или /skip:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.entering_prod_doc)

@dp.message(AdminStates.entering_prod_data, F.text)
async def product_data_text(message: Message, state: FSMContext):
    items = [line.strip() for line in message.text.split("\n") if line.strip()]
    await state.update_data(product_data=items)
    await message.answer("Отправьте документ к товару (необязательно) или /skip:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.entering_prod_doc)

@dp.message(AdminStates.entering_prod_doc, F.document)
async def product_doc(message: Message, state: FSMContext):
    doc_id = message.document.file_id
    await state.update_data(product_doc=doc_id)
    await finalize_product_creation(message, state)

@dp.message(AdminStates.entering_prod_doc, F.text == "/skip")
async def product_skip_doc(message: Message, state: FSMContext):
    await state.update_data(product_doc=None)
    await finalize_product_creation(message, state)

async def finalize_product_creation(message: Message, state: FSMContext):
    data = await state.get_data()
    product = {
        "name": data["product_name"],
        "price": data["product_price"],
        "descr": data["product_descr"],
        "photo": data["product_photo"],
        "data": data["product_data"]
    }
    if data.get("product_doc"):
        product["doc"] = data["product_doc"]
    DB_PRODUCTS[data["selected_category"]].append(product)
    save_all()
    await message.answer(f"✅ Товар {data['product_name']} добавлен (кол-во: {len(data['product_data'])})", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "admin_edit_product")
async def edit_products_admin(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        return
    buttons = []
    for cid, prods in DB_PRODUCTS.items():
        for idx, p in enumerate(prods):
            buttons.append([InlineKeyboardButton(text=f"{p['name']} | {p['price']}$", callback_data=f"edit:{cid}:{idx}")])
    if not buttons:
        await safe_edit_message(call, "❌ Товаров нет", reply_markup=admin_main_keyboard())
        await call.answer()
        return
    await safe_edit_message(call, "✏️ Выберите товар", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await call.answer()

@dp.callback_query(F.data.startswith("edit:"))
async def edit_product_menu(call: CallbackQuery, state: FSMContext):
    _, cid, idx = call.data.split(":")
    idx = int(idx)
    await state.update_data(edit_cat_id=cid, edit_index=idx)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Название", callback_data="edit_name")],
        [InlineKeyboardButton(text="📥 Пополнение БД", callback_data="add_stock")],
        [InlineKeyboardButton(text="💰 Цена", callback_data="edit_price")],
        [InlineKeyboardButton(text="📝 Описание", callback_data="edit_descr")],
        [InlineKeyboardButton(text="📎 Документ", callback_data="edit_doc")],
        [InlineKeyboardButton(text="❌ Удалить товар", callback_data="edit_delete_prod")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_edit_product")]
    ])
    await safe_edit_message(call, "Что меняем?", reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "edit_name")
async def edit_name(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Новое название:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.editing_name)
    await call.answer()

@dp.message(AdminStates.editing_name)
async def save_new_name(message: Message, state: FSMContext):
    data = await state.get_data()
    cid = data["edit_cat_id"]
    idx = data["edit_index"]
    DB_PRODUCTS[cid][idx]["name"] = message.text
    save_all()
    await message.answer("✅ Название изменено", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "add_stock")
async def add_stock(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Отправьте новые товары построчно или текстовым документом:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.adding_stock)
    await call.answer()

@dp.message(AdminStates.adding_stock, F.document)
async def add_stock_doc(message: Message, state: FSMContext):
    file_id = message.document.file_id
    file = await bot.get_file(file_id)
    file_path = file.file_path
    downloaded = await bot.download_file(file_path)
    content = downloaded.read().decode('utf-8')
    new_items = [line.strip() for line in content.split("\n") if line.strip()]
    data = await state.get_data()
    cid = data["edit_cat_id"]
    idx = data["edit_index"]
    DB_PRODUCTS[cid][idx]["data"].extend(new_items)
    save_all()
    await message.answer(f"✅ Добавлено {len(new_items)} шт. Теперь всего: {len(DB_PRODUCTS[cid][idx]['data'])}", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.message(AdminStates.adding_stock, F.text)
async def add_stock_text(message: Message, state: FSMContext):
    new_items = [line.strip() for line in message.text.split("\n") if line.strip()]
    data = await state.get_data()
    cid = data["edit_cat_id"]
    idx = data["edit_index"]
    DB_PRODUCTS[cid][idx]["data"].extend(new_items)
    save_all()
    await message.answer(f"✅ Добавлено {len(new_items)} шт. Теперь всего: {len(DB_PRODUCTS[cid][idx]['data'])}", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "edit_price")
async def edit_price(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Новая цена:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.editing_price)
    await call.answer()

@dp.message(AdminStates.editing_price)
async def save_new_price(message: Message, state: FSMContext):
    try:
        price = float(message.text)
    except:
        await message.answer("Число", reply_markup=get_open_menu_keyboard())
        return
    data = await state.get_data()
    cid = data["edit_cat_id"]
    idx = data["edit_index"]
    DB_PRODUCTS[cid][idx]["price"] = price
    save_all()
    await message.answer("✅ Цена изменена", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "edit_descr")
async def edit_descr(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Новое описание:", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.editing_descr)
    await call.answer()

@dp.message(AdminStates.editing_descr)
async def save_new_descr(message: Message, state: FSMContext):
    data = await state.get_data()
    cid = data["edit_cat_id"]
    idx = data["edit_index"]
    DB_PRODUCTS[cid][idx]["descr"] = message.text
    save_all()
    await message.answer("✅ Описание изменено", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "edit_doc")
async def edit_doc(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Отправьте новый документ для этого товара (или /skip чтобы удалить текущий):", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.editing_doc)
    await call.answer()

@dp.message(AdminStates.editing_doc, F.document)
async def save_edit_doc(message: Message, state: FSMContext):
    doc_id = message.document.file_id
    data = await state.get_data()
    cid = data["edit_cat_id"]
    idx = data["edit_index"]
    DB_PRODUCTS[cid][idx]["doc"] = doc_id
    save_all()
    await message.answer("✅ Документ обновлён.", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.message(AdminStates.editing_doc, F.text == "/skip")
async def delete_edit_doc(message: Message, state: FSMContext):
    data = await state.get_data()
    cid = data["edit_cat_id"]
    idx = data["edit_index"]
    if "doc" in DB_PRODUCTS[cid][idx]:
        del DB_PRODUCTS[cid][idx]["doc"]
    save_all()
    await message.answer("✅ Документ удалён.", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "edit_delete_prod")
async def delete_product(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    cid = data["edit_cat_id"]
    idx = data["edit_index"]
    removed = DB_PRODUCTS[cid].pop(idx)
    save_all()
    await safe_edit_message(call, f"✅ Товар {removed['name']} удалён", reply_markup=admin_main_keyboard())
    await state.clear()
    await call.answer()

@dp.callback_query(F.data == "admin_mailing")
async def start_mailing(call: CallbackQuery, state: FSMContext):
    await call.message.answer("📢 Отправьте сообщение для рассылки (текст, фото, видео и т.д.)", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.waiting_mailing_message)
    await call.answer()

@dp.message(StateFilter(AdminStates.waiting_mailing_message), F.content_type.in_(
    ['text', 'photo', 'video', 'document', 'audio', 'voice', 'sticker', 'animation', 'video_note']))
async def get_mailing_message(message: Message, state: FSMContext):
    await state.update_data(mailing_from_chat_id=message.chat.id, mailing_message_id=message.message_id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Отправить", callback_data="mailing_confirm")],
        [InlineKeyboardButton(text="❌ Отменить", callback_data="mailing_cancel")]
    ])
    await message.answer("Подтвердите рассылку", reply_markup=kb)
    await state.set_state(AdminStates.waiting_mailing_confirm)

@dp.message(StateFilter(AdminStates.waiting_mailing_message))
async def invalid_mailing_message(message: Message):
    await message.answer("❌ Неподдерживаемый тип", reply_markup=get_open_menu_keyboard())
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(StateFilter(AdminStates.waiting_mailing_confirm), F.data == "mailing_confirm")
async def confirm_mailing(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    from_id = data.get("mailing_from_chat_id")
    msg_id = data.get("mailing_message_id")
    if not from_id or not msg_id:
        await call.message.edit_text("❌ Ошибка")
        await state.clear()
        return
    if not users:
        await call.message.edit_text("❌ Нет пользователей")
        await state.clear()
        return
    await call.message.edit_text("🚀 Рассылка началась...")
    success = 0
    fail = 0
    sem = asyncio.Semaphore(10)
    async def send_one(uid):
        nonlocal success, fail
        try:
            async with sem:
                await bot.copy_message(chat_id=uid, from_chat_id=from_id, message_id=msg_id)
                success += 1
        except:
            fail += 1
    tasks = [send_one(uid) for uid in users]
    await asyncio.gather(*tasks)
    await call.message.answer(f"✅ Рассылка завершена\n📨 Успешно: {success}\n❌ Ошибок: {fail}\n👥 Всего: {len(users)}", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await call.message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(StateFilter(AdminStates.waiting_mailing_confirm), F.data == "mailing_cancel")
async def cancel_mailing(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("❌ Отменено")
    await state.clear()
    await call.message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "admin_notification_media")
async def notification_media_settings(call: CallbackQuery, state: FSMContext):
    status = "✅ Установлено" if NOTIFICATION_MEDIA_FILE_ID else "❌ Не установлено"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🖼 Загрузить фото/GIF", callback_data="set_media")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data="clear_media")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_panel")]
    ])
    await safe_edit_message(call, f"📸 Медиа для уведомлений о продажах и пополнениях:\n{status}", reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "set_media")
async def set_media_start(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Отправьте фото или GIF", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.waiting_notification_media)
    await call.answer()

@dp.callback_query(F.data == "clear_media")
async def clear_media(call: CallbackQuery):
    global NOTIFICATION_MEDIA_FILE_ID, NOTIFICATION_MEDIA_TYPE
    NOTIFICATION_MEDIA_FILE_ID = None
    NOTIFICATION_MEDIA_TYPE = None
    await safe_edit_message(call, "✅ Медиа удалено", reply_markup=admin_main_keyboard())
    await call.answer()

@dp.message(StateFilter(AdminStates.waiting_notification_media), F.photo)
async def save_photo_media(message: Message, state: FSMContext):
    global NOTIFICATION_MEDIA_FILE_ID, NOTIFICATION_MEDIA_TYPE
    NOTIFICATION_MEDIA_FILE_ID = message.photo[-1].file_id
    NOTIFICATION_MEDIA_TYPE = 'photo'
    await message.answer("✅ Фото сохранено для уведомлений о продажах и пополнениях", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.message(StateFilter(AdminStates.waiting_notification_media), F.animation)
async def save_animation_media(message: Message, state: FSMContext):
    global NOTIFICATION_MEDIA_FILE_ID, NOTIFICATION_MEDIA_TYPE
    NOTIFICATION_MEDIA_FILE_ID = message.animation.file_id
    NOTIFICATION_MEDIA_TYPE = 'animation'
    await message.answer("✅ GIF сохранён для уведомлений о продажах и пополнениях", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.message(StateFilter(AdminStates.waiting_notification_media))
async def invalid_media(message: Message):
    await message.answer("❌ Отправьте фото или GIF", reply_markup=get_open_menu_keyboard())

@dp.callback_query(F.data == "admin_welcome_media")
async def welcome_media_settings(call: CallbackQuery, state: FSMContext):
    status = "✅ Установлено" if WELCOME_MEDIA_FILE_ID else "❌ Не установлено"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🖼 Загрузить фото/GIF", callback_data="set_welcome_media")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data="clear_welcome_media")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_panel")]
    ])
    await safe_edit_message(call, f"🖼 Приветственное медиа (отправляется при /start и при нажатии «ОТКРЫТЬ МЕНЮ»):\n{status}", reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "set_welcome_media")
async def set_welcome_media_start(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Отправьте фото или GIF, которое будет показываться при приветствии и при нажатии «ОТКРЫТЬ МЕНЮ».", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.waiting_welcome_media)
    await call.answer()

@dp.callback_query(F.data == "clear_welcome_media")
async def clear_welcome_media(call: CallbackQuery):
    global WELCOME_MEDIA_FILE_ID, WELCOME_MEDIA_TYPE
    WELCOME_MEDIA_FILE_ID = None
    WELCOME_MEDIA_TYPE = None
    if os.path.exists(WELCOME_MEDIA_FILE):
        os.remove(WELCOME_MEDIA_FILE)
    save_all()
    await safe_edit_message(call, "✅ Приветственное медиа удалено.", reply_markup=admin_main_keyboard())
    await call.answer()

@dp.message(StateFilter(AdminStates.waiting_welcome_media), F.photo)
async def save_welcome_photo(message: Message, state: FSMContext):
    global WELCOME_MEDIA_FILE_ID, WELCOME_MEDIA_TYPE
    WELCOME_MEDIA_FILE_ID = message.photo[-1].file_id
    WELCOME_MEDIA_TYPE = 'photo'
    save_all()
    await message.answer("✅ Приветственное фото сохранено.", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.message(StateFilter(AdminStates.waiting_welcome_media), F.animation)
async def save_welcome_animation(message: Message, state: FSMContext):
    global WELCOME_MEDIA_FILE_ID, WELCOME_MEDIA_TYPE
    WELCOME_MEDIA_FILE_ID = message.animation.file_id
    WELCOME_MEDIA_TYPE = 'animation'
    save_all()
    await message.answer("✅ Приветственный GIF сохранён.", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.message(StateFilter(AdminStates.waiting_welcome_media))
async def invalid_welcome_media(message: Message):
    await message.answer("❌ Отправьте фото или GIF.", reply_markup=get_open_menu_keyboard())

@dp.callback_query(F.data == "admin_promocodes")
async def promo_admin(call: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Создать промокод", callback_data="admin_create_promo")],
        [InlineKeyboardButton(text="🗑 Удалить промокод", callback_data="admin_delete_promo")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_panel")]
    ])
    await safe_edit_message(call, "🎫 Управление промокодами", reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "admin_create_promo")
async def create_promo_start(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Введите название промокода (латиница/цифры):", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.waiting_promo_name)
    await call.answer()

@dp.message(AdminStates.waiting_promo_name)
async def promo_name(message: Message, state: FSMContext):
    name = message.text.strip().upper()
    if name in promocodes:
        await message.answer("❌ Промокод уже существует. Введите другой.", reply_markup=ReplyKeyboardRemove())
        return
    await state.update_data(promo_name=name)
    await message.answer("Введите скидку в % (0, если нет скидки):", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.waiting_promo_discount)

@dp.message(AdminStates.waiting_promo_discount)
async def promo_discount(message: Message, state: FSMContext):
    try:
        disc = float(message.text.strip())
        if disc < 0 or disc > 100:
            raise ValueError
    except:
        await message.answer("❌ Введите число от 0 до 100", reply_markup=ReplyKeyboardRemove())
        return
    await state.update_data(discount=disc)
    await message.answer("Введите бонус в USD (0, если нет бонуса):", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.waiting_promo_bonus)

@dp.message(AdminStates.waiting_promo_bonus)
async def promo_bonus(message: Message, state: FSMContext):
    try:
        bonus = float(message.text.strip())
        if bonus < 0:
            raise ValueError
    except:
        await message.answer("❌ Введите число ≥0", reply_markup=ReplyKeyboardRemove())
        return
    await state.update_data(bonus=bonus)
    await message.answer("Введите максимальное количество активаций (0 - безлимит):", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AdminStates.waiting_promo_max_uses)

@dp.message(AdminStates.waiting_promo_max_uses)
async def promo_max_uses(message: Message, state: FSMContext):
    try:
        max_uses = int(message.text.strip())
        if max_uses < 0:
            raise ValueError
    except:
        await message.answer("❌ Введите целое неотрицательное число", reply_markup=ReplyKeyboardRemove())
        return
    data = await state.get_data()
    promocodes[data["promo_name"]] = {
        "discount_percent": data["discount"],
        "bonus_amount": data["bonus"],
        "max_uses": max_uses if max_uses > 0 else None,
        "uses": 0,
        "activated_by": []
    }
    save_all()
    await message.answer(f"✅ Промокод {data['promo_name']} создан.", reply_markup=get_open_menu_keyboard())
    await state.clear()
    await message.answer("Админ панель:", reply_markup=admin_main_keyboard())

@dp.callback_query(F.data == "admin_delete_promo")
async def delete_promo_list(call: CallbackQuery):
    if not promocodes:
        await safe_edit_message(call, "Нет промокодов.", reply_markup=admin_main_keyboard())
        await call.answer()
        return
    kb = []
    for code in promocodes:
        kb.append([InlineKeyboardButton(text=code, callback_data=f"delpromo_{code}")])
    kb.append([InlineKeyboardButton(text="🔙 Назад", callback_data="admin_promocodes")])
    await safe_edit_message(call, "Выберите промокод для удаления:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()

@dp.callback_query(F.data.startswith("delpromo_"))
async def delete_promo_exec(call: CallbackQuery):
    code = call.data.split("_",1)[1]
    if code in promocodes:
        del promocodes[code]
        save_all()
        await safe_edit_message(call, f"✅ Промокод {code} удалён.", reply_markup=admin_main_keyboard())
    else:
        await safe_edit_message(call, "❌ Не найден.", reply_markup=admin_main_keyboard())
    await call.answer()

# =========================================================
# ЗАПУСК
# =========================================================

async def main():
    load_all()
    print(f"✅ Загружено: {len(users)} пользователей, {len(users_data)} профилей")
    # Запускаем веб-сервер для health check (чтобы платформы не ругались на "Unexposed service")
    asyncio.create_task(start_web_server())
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())