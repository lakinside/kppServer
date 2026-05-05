import logging
from telegram import (
    Update,
    ReplyKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardRemove
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler
)
import sqlite3
import os
from datetime import datetime

# Конфигурация
db_path = 'license_plates.db'
BOT_TOKEN = "tg-bot-token"  # Замените на ваш токен
ADMIN_IDS = [123123123]  # Замените на ваш Telegram ID

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Состояния для ConversationHandler
PHONE, CHECK_EPOSELOK = range(2)

# Инициализация базы данных
def init_db():
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS phone_to_chat_id (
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
    conn.close()
    logger.info("База данных инициализирована")


# Функция для сохранения пользователя в БД
def save_user(chat_id, phone_number, username, first_name, last_name, house_number=None):
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT OR REPLACE INTO phone_to_chat_id 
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
            UPDATE phone_to_chat_id SET house_number = ? WHERE chat_id = ?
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

        cursor.execute('SELECT * FROM phone_to_chat_id WHERE chat_id = ?', (chat_id,))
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

        cursor.execute('SELECT * FROM phone_to_chat_id WHERE chat_id = ?', (chat_id,))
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


# Команда /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    chat_id = update.message.chat_id

    logger.info(f"Пользователь {user.id} запустил бота")

    # Проверяем, зарегистрирован ли пользователь
    user_data = get_user_info(chat_id)
    if user_data and user_data[5]:  # Если есть house_number
        await update.message.reply_text(
            f"Привет, {user.first_name}! Вы уже зарегистрированы в системе.\n"
            f"Ваш номер дома: {user_data[5]}"
        )
        return ConversationHandler.END
    elif user_data and not user_data[5]:  # Если нет house_number
        # Предлагаем продолжить регистрацию
        keyboard = [
            [KeyboardButton("📱 Продолжить регистрацию", request_contact=True)]
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

        await update.message.reply_text(
            f"Привет, {user.first_name}! Вы начали регистрацию, но она не завершена.\n\n"
            "Ваш номер телефона не найден в системе Е-Поселок. "
            "Нажмите кнопку ниже чтобы проверить еще раз.",
            reply_markup=reply_markup
        )
        return PHONE

    # Новый пользователь
    keyboard = [
        [KeyboardButton("📱 Отправить номер телефона", request_contact=True)]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)

    await update.message.reply_text(
        f"Добро пожаловать, {user.first_name}!\n\n"
        "Для регистрации в системе поделитесь своим номером телефона, "
        "нажав кнопку ниже.\n\n"
        "⚠️ Ваш номер будет проверен в системе Е-Поселок.",
        reply_markup=reply_markup
    )

    return PHONE


# Обработка номера телефона
async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    contact = update.message.contact

    if contact and contact.user_id == user.id:
        phone_number = contact.phone_number

        # Сохраняем номер в контексте для повторного использования
        context.user_data['phone_number'] = phone_number
        context.user_data['user_info'] = {
            'username': user.username,
            'first_name': user.first_name,
            'last_name': user.last_name
        }

        # Проверяем номер в Е-Поселке
        await update.message.reply_text(
            "🔍 Проверяем ваш номер в системе Е-Поселок...",
            reply_markup=ReplyKeyboardRemove()
        )

        return await check_phone_in_eposelok(update, context)
    else:
        await update.message.reply_text(
            "⚠️ Пожалуйста, поделитесь именно своим номером телефона, используя кнопку ниже.",
            reply_markup=ReplyKeyboardRemove()
        )
        return ConversationHandler.END


# Функция проверки номера в Е-Поселке
async def check_phone_in_eposelok(update: Update, context: ContextTypes.DEFAULT_TYPE):
    phone_number = context.user_data['phone_number']
    user_info = context.user_data['user_info']
    chat_id = update.message.chat_id

    # Проверяем номер через API
    result = check_eposelok(phone_number)

    if result['success']:
        # Номер найден в Е-Поселке, сохраняем пользователя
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
                phone_number=phone_number,
                username=user_info['username'],
                first_name=user_info['first_name'],
                last_name=user_info['last_name'],
                house_number=house_number
            )

        if success:
            await update.message.reply_text(
                f"✅ Всё получилось!\n\n"
                f"Теперь вы будете получать уведомления о проезде гостей для дома {house_number}\n\n"
            )
            logger.info(f"Пользователь {user_info['first_name']} успешно зарегистрирован")
        else:
            await update.message.reply_text(
                "❌ Произошла ошибка при сохранении данных. Пожалуйста, попробуйте еще раз с помощью /start"
            )

        return ConversationHandler.END

    else:
        # Номер не найден в Е-Поселке
        error_type = result.get('error')

        if error_type == 'house_number_not_found':
            message_text = (
                "❌ Регистрация невозможна\n\n"
                f"Ваш номер телефона ({phone_number}) не найден в системе Е-Поселок.\n\n"
                "Добавьте его в Е-Поселок, тогда вы сможете не только получать уведомления, но и звонить на КПП.\n\n"
                "Система Е-Поселок: https://lk-santoriya.e-poselok.ru/\n\n"
                "Как добавить номер в Е-Поселок: https://santoriya.ru/howto#add-phone\n\n"
                "Как добавите, возвращайтесь и попробуйте еще раз."
            )

            # Сохраняем пользователя без house_number для отслеживания
            if not user_exists(chat_id):
                save_user(
                    chat_id=chat_id,
                    phone_number=phone_number,
                    username=user_info['username'],
                    first_name=user_info['first_name'],
                    last_name=user_info['last_name'],
                    house_number=None
                )

        elif error_type in ['connection_error', 'timeout_error', 'request_error']:
            message_text = (
                "❌ Временная ошибка системы\n\n"
                "Не удалось проверить ваш номер в системе Е-Поселок. "
                "Пожалуйста, попробуйте позже."
            )
        elif error_type == 'api_error':
            message_text = (
                "❌ Сервер вернул ошибку. "
                "Пожалуйста, попробуйте позже."
            )
        else:
            message_text = (
                "❌ Произошла непредвиденная ошибка\n\n"
                "Пожалуйста, попробуйте позже или обратитесь к администратору."
            )

        # Создаем клавиатуру с кнопкой повторной проверки
        keyboard = [
            [KeyboardButton("🔄 Проверить Е-Поселок еще раз")],
            [KeyboardButton("❌ Отменить регистрацию")]
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

        await update.message.reply_text(
            message_text,
            reply_markup=reply_markup
        )

        return CHECK_EPOSELOK


# Обработка повторной проверки
async def check_again(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🔍 Повторно проверяем ваш номер в системе Е-Поселок..."
    )

    return await check_phone_in_eposelok(update, context)


# Обработка отмены регистрации
async def cancel_registration(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Регистрация отменена. Вы всегда можете начать заново с помощью /start",
        reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END


# Команда для просмотра статистики
async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id

    # Проверка прав администратора
    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ У вас нет прав для выполнения этой команды.")
        return

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        cursor.execute('SELECT COUNT(*) FROM phone_to_chat_id')
        total_count = cursor.fetchone()[0]

        cursor.execute('SELECT COUNT(*) FROM phone_to_chat_id WHERE house_number IS NOT NULL')
        registered_count = cursor.fetchone()[0]

        cursor.execute('SELECT COUNT(*) FROM phone_to_chat_id WHERE house_number IS NULL')
        pending_count = cursor.fetchone()[0]

        cursor.execute('SELECT MAX(registered_at) FROM phone_to_chat_id')
        last_registration = cursor.fetchone()[0]

        conn.close()

        await update.message.reply_text(
            f"📊 Статистика бота:\n\n"
            f"• Всего пользователей: {total_count}\n"
            f"• Успешно зарегистрировано: {registered_count}\n"
            f"• Ожидают регистрации: {pending_count}\n"
            f"• Последняя регистрация: {last_registration or 'Нет данных'}"
        )
    except Exception as e:
        logger.error(f"Ошибка получения статистики: {e}")
        await update.message.reply_text("❌ Ошибка при получении статистики")


# Команда для проверки своей регистрации
async def my_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    chat_id = update.message.chat_id

    try:
        user_data = get_user_info(chat_id)

        if user_data:
            status = "✅ Зарегистрирован" if user_data[5] else "❌ Ожидает регистрации (номер не найден в Е-Поселке)"

            await update.message.reply_text(
                f"📋 Ваши данные:\n\n"
                f"• Номер телефона: {user_data[1]}\n"
                f"• Номер дома: {user_data[5] or 'Не назначен'}\n"
                f"• Статус: {status}\n"
                f"• Зарегистрирован: {user_data[6]}"
            )
        else:
            await update.message.reply_text(
                "❌ Вы еще не начинали регистрацию. Используйте /start для начала регистрации."
            )
    except Exception as e:
        logger.error(f"Ошибка получения информации: {e}")
        await update.message.reply_text("❌ Ошибка при получении информации")


# Команда для экспорта данных
async def export_data(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id

    # Проверка прав администратора
    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ У вас нет прав для выполнения этой команды.")
        return

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT chat_id, phone_number, username, first_name, last_name, house_number, registered_at 
            FROM phone_to_chat_id
        ''')
        users = cursor.fetchall()

        conn.close()

        if users:
            # Создаем текстовый файл с данными
            filename = f"users_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            with open(filename, 'w', encoding='utf-8') as f:
                f.write("Chat ID\tPhone Number\tUsername\tFirst Name\tLast Name\tHouse Number\tRegistered At\n")
                f.write("-" * 100 + "\n")
                for user in users:
                    f.write(
                        f"{user[0]}\t{user[1]}\t{user[2] or 'N/A'}\t{user[3] or 'N/A'}\t{user[4] or 'N/A'}\t{user[5] or 'N/A'}\t{user[6]}\n")

            # Отправляем файл
            with open(filename, 'rb') as f:
                await update.message.reply_document(
                    document=f,
                    filename=filename,
                    caption=f"📁 Экспорт данных пользователей\nВсего записей: {len(users)}"
                )

            # Удаляем временный файл
            os.remove(filename)
        else:
            await update.message.reply_text("📭 Нет данных для экспорта.")
    except Exception as e:
        logger.error(f"Ошибка экспорта данных: {e}")
        await update.message.reply_text("❌ Ошибка при экспорте данных")


# Обработка неизвестных команд
async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "❓ Неизвестная команда."
    )


# Основная функция
def main():
    # Инициализация базы данных
    init_db()

    # Создание приложения
    application = Application.builder().token(BOT_TOKEN).build()

    # Настройка ConversationHandler для регистрации
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler('start', start)],
        states={
            PHONE: [
                MessageHandler(filters.CONTACT, get_phone),
            ],
            CHECK_EPOSELOK: [
                MessageHandler(filters.Text("🔄 Проверить Е-Поселок еще раз"), check_again),
                MessageHandler(filters.Text("❌ Отменить регистрацию"), cancel_registration),
                MessageHandler(filters.TEXT & ~filters.COMMAND, cancel_registration)
            ],
        },
        fallbacks=[
            CommandHandler('cancel', cancel_registration),
            CommandHandler('start', start)
        ]
    )

    # Добавление обработчиков команд
    application.add_handler(conv_handler)
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(CommandHandler("my_info", my_info))
    application.add_handler(CommandHandler("export", export_data))

    # Обработчик неизвестных команд
    application.add_handler(MessageHandler(filters.COMMAND, unknown))

    # Запуск бота
    logger.info("Бот запущен...")
    print("=" * 50)
    print("🤖 Бот успешно запущен!")
    print("⏹️  Нажмите Ctrl+C для остановки")
    print("=" * 50)

    try:
        application.run_polling()
    except KeyboardInterrupt:
        logger.info("Бот остановлен пользователем")
        print("\n🛑 Бот остановлен")
    except Exception as e:
        logger.error(f"Ошибка запуска бота: {e}")
        print(f"❌ Ошибка запуска бота: {e}")


if __name__ == '__main__':
    main()