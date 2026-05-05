import asyncio
import logging
import sqlite3
import re
import os, sys
from datetime import datetime
from contextlib import contextmanager

from maxapi import Bot, Dispatcher
from maxapi.types import Command, MessageCreated, RequestContactButton, attachments, ContactAttachmentPayload
from maxapi.utils.inline_keyboard import InlineKeyboardBuilder
from maxapi.context import MemoryContext, StatesGroup, State
from maxapi.enums.parse_mode import ParseMode
from vobject import readOne

# Бот для Макс, запускается отдельно от основного сервера

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Инициализация бота и диспетчера
BOT_TOKEN = 'bot-token'
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Конфигурация базы данных
db_path = 'license_plates.db'

# Setup logging
def setup_logging():
    log_dir = "/root/max-auth-bot/"
    log_file = os.path.join(log_dir, "max_auth_bot.log")

    # Create log directory if it doesn't exist
    if not os.path.exists(log_dir):
        try:
            os.makedirs(log_dir, exist_ok=True)
        except Exception as e:
            print(f"ERROR: Cannot create log directory {log_dir}: {e}")
            return False

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(sys.stdout)
        ]
    )

    return True

# Инициализация базы данных
def init_database():
    """Создание таблицы в базе данных при первом запуске"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS phone_to_max_chat_id (
                chat_id INTEGER PRIMARY KEY,
                phone_number TEXT NOT NULL,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                house_number TEXT,
                registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()
    logger.info("✅ База данных инициализирована")
# Функция для сохранения пользователя в БД
def save_user(chat_id, phone_number, username, first_name, last_name, house_number=None):
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT OR REPLACE INTO phone_to_max_chat_id 
            (chat_id, phone_number, username, first_name, last_name, house_number)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (chat_id, phone_number, username, first_name, last_name, house_number))

        conn.commit()
        conn.close()
        logger.info(f"Пользователь {chat_id} сохранен в БД")
        return True
    except Exception as e:
        logger.error(f"Ошибка сохранения пользователя: {e}")
        return False


# Функция для обновления house_number
def update_house_number(chat_id, house_number):
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        cursor.execute('''
            UPDATE phone_to_max_chat_id SET house_number = ? WHERE chat_id = ?
        ''', (house_number, chat_id))

        conn.commit()
        conn.close()
        logger.info(f"Номер дома обновлен для пользователя {chat_id}")
        return True
    except Exception as e:
        logger.error(f"Ошибка обновления номера дома: {e}")
        return False


# Функция для проверки существования пользователя
def user_exists(chat_id):
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM phone_to_max_chat_id WHERE chat_id = ?', (chat_id,))
        user = cursor.fetchone()

        conn.close()
        return user is not None
    except Exception as e:
        logger.error(f"Ошибка проверки пользователя: {e}")
        return False


# Функция для получения информации о пользователе
def get_user_info(chat_id):
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM phone_to_max_chat_id WHERE chat_id = ?', (chat_id,))
        user = cursor.fetchone()

        conn.close()
        return user
    except Exception as e:
        logger.error(f"Ошибка получения информации о пользователе: {e}")
        return None

# Функция для проверки номера в Е-Поселке
def check_eposelok(phone_number):
    try:
        # Убираем все нецифровые символы из номера
        clean_phone = ''.join(filter(str.isdigit, phone_number))

        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()

            # Search contacts
            cursor.execute('''
                SELECT house_number, owner_first_name || ' ' || owner_fathers_name as owner_short_name, debt_sum, owner_last_name || ' ' || owner_first_name || ' ' || owner_fathers_name as owner_full_name
                FROM contacts 
                WHERE callerid = ?
            ''', (f'{clean_phone}',))
            search_result = cursor.fetchone()

        if search_result:
            house_number = search_result[0]
            logger.info(f"Найден номер дома {house_number} для номера {clean_phone}")
            return {'success': True, 'house_number': house_number}
        else:
            logger.info(f"Номер дома не найден для номера {clean_phone}")
            return {'success': False, 'error': 'house_number_not_found'}
    except Exception as e:
        logger.error(f"Неожиданная ошибка при проверке Е-Поселка: {e}")
        return {'success': False, 'error': 'unexpected_error'}

# Контекстный менеджер для работы с БД
@contextmanager
def get_db_connection():
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def normalize_phone(phone_text: str) -> str:
    """
    Приводит номер телефона к стандартному формату.
    Убирает все кроме цифр и проверяет длину (10 или 11 цифр).
    Возвращает нормализованный номер или None, если формат неверный.
    """
    # Убираем все кроме цифр
    digits = re.sub(r'\D', '', phone_text)

    # Проверяем длину
    if len(digits) == 10:
        # Добавляем 7 в начало для 10-значных номеров
        return '7' + digits
    elif len(digits) == 11 and digits.startswith(('7', '8')):
        # Если номер начинается с 7 или 8, заменяем 8 на 7
        if digits.startswith('8'):
            return '7' + digits[1:]
        return digits
    else:
        return None


def get_user_by_chat_id(chat_id: int):
    """Получение информации о пользователе по chat_id"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM phone_to_max_chat_id WHERE chat_id = ?",
            (chat_id,)
        )
        return cursor.fetchone()


def create_or_update_user(chat_id: int, phone_number: str, first_name: str = '', last_name: str = ''):
    """
    Создает или обновляет запись пользователя.
    Если пользователь с таким chat_id уже существует и auth_complete=0, обновляет запись.
    Если auth_complete=1, возвращает False.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Проверяем существующего пользователя
        existing_user = cursor.execute(
            "SELECT auth_complete FROM phone_to_max_chat_id WHERE chat_id = ?",
            (chat_id,)
        ).fetchone()

        if existing_user:
            if existing_user['auth_complete'] == 1:
                # Пользователь уже полностью зарегистрирован
                return False
            else:
                # Обновляем существующую незавершенную запись
                cursor.execute('''
                    UPDATE phone_to_max_chat_id 
                    SET phone_number = ?, first_name = ?, last_name = ?, 
                        registered_at = CURRENT_TIMESTAMP
                    WHERE chat_id = ?
                ''', (phone_number, first_name, last_name, chat_id))
                conn.commit()
                return True
        else:
            # Создаем новую запись
            cursor.execute('''
                INSERT INTO phone_to_max_chat_id 
                (chat_id, phone_number, first_name, last_name, auth_complete)
                VALUES (?, ?, ?, ?, 0)
            ''', (chat_id, phone_number, first_name, last_name))
            conn.commit()
            return True


class RegistrationStates(StatesGroup):
    """Состояния регистрации"""
    waiting_for_phone = State()
    registration_complete = State()


@dp.bot_started()
async def start_registration(event: MessageCreated, context: MemoryContext):
    """Обработка команды /start - начало регистрации"""
    chat_id = event.from_user.user_id
    first_name = getattr(event.from_user, 'first_name', '')
    last_name = getattr(event.from_user, 'last_name', '')

    logger.info(f"🚀 Команда /start от пользователя {chat_id} ({first_name} {last_name})")

    user_data = get_user_info(chat_id)
    print(user_data)
    if user_data and user_data[5]:  # Если есть house_number
        #await bot.send_message(
        #    user_id=chat_id,
        #    text=f"Привет, {first_name}! Вы уже зарегистрированы.\n"
        #    f"Ваш номер дома: {user_data[5]}"
        #)
        #await context.set_state(RegistrationStates.registration_complete)
        return
    elif not user_data or (user_data and not user_data[5]):  # Если нет house_number

        # Начинаем процесс регистрации
        await context.set_state(RegistrationStates.waiting_for_phone)

        reply_kb = InlineKeyboardBuilder()
        reply_kb.row(RequestContactButton(text="📱 Отправить номер телефона"))

        await bot.send_message(
            user_id=chat_id,
            text=f"Добро пожаловать, {first_name}!\n\n"      
                "Для регистрации в системе поделитесь своим номером телефона, "
                "нажав кнопку ниже.\n\n"
                "⚠️ Ваш номер будет проверен в системе Е-Поселок.",
            attachments=[reply_kb.as_markup()]
        )

def parse_tel(v: str) -> str | None:
    try:
        c = readOne(v)
        tel = c.tel.value
        valid = (
            isinstance(tel, str)
            and (tel.startswith("7") or tel.startswith("8"))
            and tel.isnumeric()
            and len(tel) == 11
        )
        return tel if valid else None
    except:
        return None

@dp.message_created(RegistrationStates.waiting_for_phone)
async def process_phone_number(event: MessageCreated, context: MemoryContext):
    """Обработка введенного номера телефона"""
    chat_id = event.from_user.user_id

    if event.message.body.attachments and isinstance(
            contact := event.message.body.attachments[0], attachments.Contact
    ):
        if contact.payload and isinstance(
                contact.payload, ContactAttachmentPayload
        ):
            print(contact.payload.vcf_info)
            tel = parse_tel(contact.payload.vcf_info)
            print(tel)
            if not (
                    tel
                    and contact.payload.max_info
                    and event.from_user
                    and contact.payload.max_info.user_id == event.from_user.user_id
            ):
                reply_kb = InlineKeyboardBuilder()
                reply_kb.row(RequestContactButton(text="📱 Отправить номер телефона"))
                await event.message.answer(text="⚠️ Пожалуйста, поделитесь именно своим номером телефона, используя кнопку ниже.",
                                            attachments=[reply_kb.as_markup()])
                return

    logger.info(f"📱 Получен номер телефона от {chat_id}: {tel}")

    # Нормализуем номер телефона
    normalized_phone = normalize_phone(tel)

    if not normalized_phone:
        # Неверный формат номера
        await bot.send_message(
            user_id=chat_id,
            text='❌ Неверный формат номера телефона.'
        )
        return

    result = check_eposelok(normalized_phone)

    if result['success']:
        house_number = result['house_number']

        # Проверяем, существует ли уже пользователь
        existing_user = get_user_info(chat_id)
        if existing_user:
            # Обновляем существующего пользователя
            success = update_house_number(chat_id, house_number)
        else:
            # Создаем нового пользователя
            success = save_user(
                chat_id=chat_id,
                phone_number=normalized_phone,
                username=event.from_user.username,
                first_name=event.from_user.first_name,
                last_name=event.from_user.last_name,
                house_number=house_number
            )

            if success:
                await bot.send_message(
                    user_id=chat_id,
                    text=f"✅ Всё получилось!\n\n"
                            f"Теперь вы будете получать уведомления о проезде гостей для дома {house_number}\n\n"
                )
                logger.info(f"Пользователь {event.from_user.first_name} успешно зарегистрирован")
            else:
                await bot.send_message(
                    user_id=chat_id,
                    text="❌ Произошла ошибка при сохранении данных. Пожалуйста, попробуйте еще раз с помощью /start"
                )
                logger.info(f"Ошибка при регистрации пользователя")

        # Проверяем, существует ли уже пользователь
        logger.info(f"Пользователь {chat_id} успешно зарегистрирован")
    else:
        await bot.send_message(
            user_id=chat_id,
            text=f"Ваш номер телефона (+{normalized_phone}) не найден в системе Е-Поселок.\n\n"
                "Добавьте его в Е-Поселок, тогда вы сможете не только получать уведомления, но и звонить на КПП.\n\n"
                "Система Е-Поселок: https://lk-santoriya.e-poselok.ru/\n\n"
                "Как добавить номер в Е-Поселок: https://santoriya.ru/howto#add-phone\n\n"
                "Как добавите, возвращайтесь и попробуйте еще раз.",
            parse_mode=ParseMode.MARKDOWN
        )
        return


    # Получаем имя пользователя из контекста
    data = await context.get_data()
    first_name = data.get('first_name', '')
    last_name = data.get('last_name', '')

    # Создаем или обновляем запись пользователя
    create_or_update_user(chat_id, normalized_phone, first_name, last_name)
    logger.info(f"✅ Пользователь {chat_id} успешно зарегистрирован с номером {normalized_phone}")


@dp.message_created()
async def handle_other_messages(event: MessageCreated, context: MemoryContext):
    """Обработка всех остальных сообщений (без состояния)"""
    await start_registration(event, context)


async def main():
    """
    Запуск бота через polling.
    """
    logger.info("🚀 Запуск бота регистрации в режиме polling...")

    # Инициализируем базу данных
    init_database()

    # Удаляем вебхуки, если они были установлены ранее
    await bot.delete_webhook()
    logger.info("🔄 Вебхуки удалены (если были)")

    # Запускаем polling
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        setup_logging()
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Бот остановлен пользователем")
    except Exception as e:
        logger.error(f"💥 Критическая ошибка: {e}")