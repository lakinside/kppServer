logFile = 'kpp.log'

sharedFilesDir = 'sharedfiles'
sharedFilesWebPath = 'http://0.0.0.0:82/' #путь по которому доступна папка sharedFilesDir по http

is_prod = False

# взять в Е-Поселок - Настройки - Системные настройки - Коды взаимодействия и API-ID - Api-token
action_id = '9999999999999999'

TELEGRAM_BOT_TOKEN = 'tg-bot-token'
TELEGRAM_CHAT_ID = -99999999999
TELEGRAM_LOG_GROUP_CHAT_ID = -99999999999999

MAX_BOT_TOKEN = 'max-bot-token'
MAX_CHAT_ID = -99999999999
MAX_LOG_GROUP_CHAT_ID = -9999999999999

DATABASE = 'license_plates.db'

camera_urls = {
    1: {1: 'rtsp://admin:admin!@192.168.1.12/stream1',
        2: 'rtsp://admin:admin!@192.168.1.14/stream1',
        3: 'rtsp://admin:admin!@192.168.1.13/stream1'},
    2: {1: 'rtsp://admin:admin!@192.168.1.16:554/1/1',
        2: 'rtsp://admin:admin!@192.168.1.15:554/1/1',
        3: 'rtsp://admin:admin!@192.168.1.13/stream1'},
    3: {1: 'rtsp://admin:admin!@192.168.1.18/stream1',
        2: 'rtsp://root:admin@192.168.1.143:554/ch0',
        3: 'rtsp://root:admin@192.168.1.127:554/ch0'}
}

smtp_server = '192.168.1.10'

smtp_port = 1025

gate_camera_ids = {1: 10,
                   2: 10,
                   3: 52}
