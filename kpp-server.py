from settings import *
from voters import *
from domofon import *
import sqlite3
import re
import json
from flask import Flask, render_template, request, jsonify, render_template_string, Response
import requests
from datetime import datetime, timedelta
import threading
import time
from apscheduler.schedulers.background import BackgroundScheduler
import logging
from logging.handlers import RotatingFileHandler
from flask_socketio import SocketIO, emit
import cv2
import os
import smtplib
from email.message import EmailMessage
import uuid
from max import *

GATES = {
    1: {'state': False, 'name': 'Gate 1', 'locked': False, 'paused_for_message': False},  # False = closed, True = open
    2: {'state': False, 'name': 'Gate 2', 'locked': False, 'paused_for_message': False},
    3: {'state': False, 'name': 'Gate 3', 'locked': False, 'paused_for_message': False}
}

TIMERS = {1: None, 2: None}

log_formatter = logging.Formatter('%(asctime)s %(levelname)s %(funcName)s(%(lineno)d) %(message)s')

last_plate_request = {
    'gate_id': None,
    'camera_id': None,
    'plate_num': None
}

house_number_from_last_call = None

# RTSP Stream Capture Function
def capture_rtsp_frame(gate_id, file_path):
    """Capture a frame from the RTSP stream"""
    # try:
    # Create a VideoCapture object to capture frames from the RTSP stream
    cap = cv2.VideoCapture(camera_urls[gate_id][1])

    # Check if the VideoCapture object was successfully opened
    if not cap.isOpened():
        print('Failed to open RTSP stream')
    else:
        # Read a frame from the RTSP stream
        ret, frame1 = cap.read()
        if not ret:
            print('Failed to read frame from RTSP stream')

    cap = cv2.VideoCapture(camera_urls[gate_id][2])

    # Check if the VideoCapture object was successfully opened
    if not cap.isOpened():
        print('Failed to open RTSP stream')
    else:
        # Read a frame from the RTSP stream
        ret, frame2 = cap.read()
        if not ret:
            print('Failed to read frame from RTSP stream')
    cap = cv2.VideoCapture(camera_urls[gate_id][3])

    # Check if the VideoCapture object was successfully opened
    if not cap.isOpened():
        print('Failed to open RTSP stream')
    else:
        # Read a frame from the RTSP stream
        ret, frame3 = cap.read()
        if not ret:
            print('Failed to read frame from RTSP stream')

    frame1 = cv2.resize(frame1, (960, 540), interpolation=cv2.INTER_AREA)
    frame2 = cv2.resize(frame2, (960, 540), interpolation=cv2.INTER_AREA)
    frame3 = cv2.resize(frame3, (1920, 540), interpolation=cv2.INTER_AREA)

    frame_res = cv2.hconcat([frame1, frame2])
    frame_res = cv2.vconcat([frame_res, frame3])

    cv2.imwrite(file_path, frame_res)
    return


def send_event_photo(gate_id):
    if not gate_id:
        return {'error': 'Invalid or missing event_type parameter'}, 400

    logging.info(f"Processing event type: {gate_id}")

    no_photo = False
    gate_names = {1: 'въезд', 2: 'выезд'}
#    try:

    file_name = f"{uuid.uuid4()}.jpg"
    file_path = f"{sharedFilesDir}{file_name}"

    #send_message_telegram(f'⚠️ Шлагбаум на {gate_names[gate_id]} открыт вручную. [📸 Фото]({sharedFilesWebPath}{file_name})',
    #              TELEGRAM_CHAT_ID)

    #send_message_telegram(f'⚠️ Шлагбаум на {gate_names[gate_id]} открыт вручную. [📸 Фото]({sharedFilesWebPath}{file_name})',
    #              TELEGRAM_LOG_GROUP_CHAT_ID)

    capture_rtsp_frame(gate_id, file_path)

    send_message_max_with_image([MAX_CHAT_ID, MAX_LOG_GROUP_CHAT_ID], file_path, f'⚠️ Шлагбаум на {gate_names[gate_id]} открыт вручную.', f'⚠️ Шлагбаум на {gate_names[gate_id]} открыт вручную. [📸 Фото]({sharedFilesWebPath}{file_name})')


    return {'result': 'OK'}, 200

'''
            # Telegram API endpoint
            api_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"

            # Prepare the request
            files = {'photo': open(frame_path, 'rb')}
            data = {'chat_id': TELEGRAM_CHAT_ID, 'caption': f'⚠️ Шлагбаум на { gate_names[gate_id] } открыт вручную.'}

            try:
                # Send the request
                response = requests.post(api_url, files=files, data=data)
                response.raise_for_status()  # Raise exception for bad status codes

                # Check if the request was successful
                result = response.json()
                if result.get('ok'):
                    print("✅ Photo sent successfully!")
                    return True
                else:
                    print(f"❌ Error: {result.get('description')}")
                    return False

            except requests.exceptions.RequestException as e:
                print(f"❌ Request error: {e}")
                return False
            except json.JSONDecodeError:
                print("❌ Invalid JSON response from Telegram")
                return False

    finally:
        # Ensure the file is closed
        if 'files' in locals():
            files['photo'].close()
        try:
            os.unlink(frame_path)
        except Exception as e:
            logging.error(f"Error deleting temp file: {str(e)}")
'''

def capture_frame_for_guest(file_path):
    """Capture a frame from the RTSP stream"""

    cap = cv2.VideoCapture(camera_urls[1][3])

    # Check if the VideoCapture object was successfully opened
    if not cap.isOpened():
        print('Failed to open RTSP stream')
        return None
    else:
        # Read a frame from the RTSP stream
        ret, frame = cap.read()
        if not ret:
            print('Failed to read frame from RTSP stream')
            return None

    frame = frame[0:1260, 1000:4000]
    frame = cv2.resize(frame, (1000, 420), interpolation=cv2.INTER_AREA)

    # Create temporary file
    cv2.imwrite(file_path, frame)
    return None


def send_guest_message(house_number, plate_number):
    if not house_number:
        return {'error': 'Invalid or missing event_type parameter'}, 400

    logging.info(f"Sending message for house {house_number}")

    time.sleep(2)

    file_name = f"{uuid.uuid4()}.jpg"
    file_path = f"{sharedFilesDir}{file_name}"

    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        #теперь макс

        cursor.execute("""  select distinct p2c.chat_id 
                                  from contacts c 
                                  join phone_to_max_chat_id p2c on replace(p2c.phone_number, '+', '') = replace(c.callerid, '+', '') 
                                where c.house_number = ?""", (house_number,))
        max_chat_ids = ([row[0] for row in cursor.fetchall()])
        max_chat_ids.append(MAX_LOG_GROUP_CHAT_ID)

        print(max_chat_ids)

        capture_frame_for_guest(file_path)

        send_message_max_with_image(max_chat_ids, file_path, f'🚗 Приехал гость **{plate_number}**', f'🚗 Приехал гость **{plate_number}**')

        cursor.execute("""  select distinct p2c.chat_id
                                  from contacts c
                                  join phone_to_chat_id p2c on replace(p2c.phone_number, '+', '') = replace(c.callerid, '+', '')
                                where c.house_number = ?""", (house_number,))
        chat_ids = cursor.fetchall()
        chat_ids.append((TELEGRAM_LOG_GROUP_CHAT_ID,))

        print(chat_ids)

        for row in chat_ids:
            chat_id = row[0]
            print(f"sending to chat_id {chat_id}")

            api_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"

            # Prepare the request
            data = {'chat_id': chat_id,
                    'text': f'🚗 Приехал гость *{plate_number}*',
                    'parse_mode': 'Markdown'}

            try:
                # Send the request
                response = requests.post(api_url, json=data, headers={"Content-Type": "application/json"})
                response.raise_for_status()  # Raise exception for bad status codes

                # Check if the request was successful
                result = response.json()

            except requests.exceptions.RequestException as e:
                print(f"❌ Request error: {e}")
            except json.JSONDecodeError:
                print("❌ Invalid JSON response from Telegram")


        # for row in chat_ids:
        #     chat_id = row[0]
        #     print(f"sending to chat_id {chat_id}")
        #
        #     # Telegram API endpoint
        #     api_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
        #
        #     # Prepare the request
        #     photo_file = open(file_path, 'rb')
        #     files = {'photo': photo_file}
        #     data = {'chat_id': chat_id,
        #             'caption': f'',
        #             'parse_mode': 'Markdown'}
        #
        #     try:
        #         # Send the request
        #         response = requests.post(api_url, files=files, data=data)
        #         response.raise_for_status()  # Raise exception for bad status codes
        #
        #         # Check if the request was successful
        #         result = response.json()
        #         if result.get('ok'):
        #             print("✅ Photo sent successfully!")
        #         else:
        #             print(f"❌ Error: {result.get('description')}")
        #
        #     except requests.exceptions.RequestException as e:
        #         print(f"❌ Request error: {e}")
        #     except json.JSONDecodeError:
        #         print("❌ Invalid JSON response from Telegram")
        #     finally:
        #         photo_file.close()

    except Exception as e:
        app_log.error(f"Ошибка отправки сообщения пользователю: {e}")
    finally:
        conn.close()
        try:
            os.unlink(file_path)
        except Exception as e:
            logging.error(f"Error deleting temp file: {str(e)}")


def send_message_telegram(message, chat_id):
    if not message or not chat_id:
        return {'error': 'Invalid or missing message parameter'}, 400

    # Telegram API endpoint
    api_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"

    # Prepare the request
    data = {'chat_id': chat_id, 'text': message, 'parse_mode': 'Markdown'}

    try:
        # Send the request
        response = requests.post(api_url, json=data, headers={"Content-Type": "application/json"})
        response.raise_for_status()  # Raise exception for bad status codes

        # Check if the request was successful
        result = response.json()
        if result.get('ok'):
            return True
        else:
            print(f"❌ Ошибка: {result.get('description')}")
            return False

    except requests.exceptions.RequestException as e:
        print(f"❌ Request error: {e}")
        return False
    except json.JSONDecodeError:
        print("❌ Invalid JSON response from Telegram")
        return False


def send_camera_event_email(camera_id):
    msg = EmailMessage()
    msg['Subject'] = f'id-{camera_id}@cctv.local'
    msg['From'] = f'id-{camera_id}@cctv.local'
    msg['To'] = f'id-{camera_id}@cctv.local'
    msg.set_content('')

    # Send the email
    with smtplib.SMTP(smtp_server, smtp_port) as smtp:
        smtp.send_message(msg)


plates_with_message_received = []
plates_with_tg_message_sent = []

scheduler = None


class LazyDecoder(json.JSONDecoder):
    def decode(self, s, **kwargs):
        regex_replacements = [
            (re.compile(r'([^\\])\\([^\\])'), r'\1\\\\\2'),
            (re.compile(r',(\s*])'), r'\1'),
        ]
        for regex, replacement in regex_replacements:
            s = regex.sub(replacement, s)
        return super().decode(s, **kwargs)

my_handler = RotatingFileHandler(logFile, mode='a', maxBytes=5 * 1024 * 1024,
                                 backupCount=2, encoding=None, delay=0)
my_handler.setFormatter(log_formatter)
my_handler.setLevel(logging.INFO)
app_log = logging.getLogger('root')
app_log.setLevel(logging.INFO)
app_log.addHandler(my_handler)

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key'
socketio = SocketIO(app)


# Initialize database
def init_db():
    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()

        # Create temporary_plates table if it doesn't exist
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS temporary_plates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                house_number TEXT(20),
                plate_number TEXT(10),
                description TEXT(200),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_temporary_plates_created_at 
            ON temporary_plates(created_at)
        ''')

        # Create eposelok_plates table if it doesn't exist
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS eposelok_plates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                house_number TEXT(20),
                plate_number TEXT(20),
                plate_type TEXT(10),
                last_updated TIMESTAMP
            )
        ''')

        # Create eposelok_plates table if it doesn't exist
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS eposelok_temp_plates_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recdate timestamp,
                house_number TEXT(20),
                plate_number TEXT(20),
                UNIQUE(recdate, house_number, plate_number)
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                callerid TEXT(20),
                house_number TEXT(20),
                owner_first_name TEXT(100),
                owner_fathers_name TEXT(100),
                owner_last_name TEXT(100),
                debt_sum integer
            )
        ''')

        # Create plate recognition log table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS phone_call_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                caller_id TEXT,
                house_number TEXT,
                call_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Create plate recognition log table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS plate_recognition_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plate_number TEXT,
                gate_id INTEGER,
                camera_id INTEGER,
                recognition_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                access_granted BOOLEAN,
                source TEXT  
            )
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_plate_recognition_log_rec_time 
            ON plate_recognition_log(recognition_time)
        ''')

        cursor.execute('''
                CREATE TABLE IF NOT EXISTS manual_open_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    gate_id INTEGER NOT NULL,
                    open_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
        conn.commit()


# Clear temporary plates daily at 3:00 AM
def clear_temporary_plates():
    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM temporary_plates")
        conn.commit()
    logging.info(f"Temporary plates cleared at {datetime.now()}")


# Background task to update long-term plates
def update_eposelok_plates():
    try:
        logging.info("Updating eposelok plates...")
        global plates_with_message_received
        global plates_with_tg_message_sent

        plates_with_message_received = []
        plates_with_tg_message_sent = []

        response = requests.get(
            "https://lk-santoriya.e-poselok.ru/cgi-bin/standalone/avto.cgi?action=sant123&gate=0&json=1",
            headers={'Accept': 'application/json'},
            timeout=10
        )

        response.raise_for_status()  # проверяем статус ответа HTTP
        data = json.loads(response.content.decode('utf-8'),
                          cls=LazyDecoder)  # data = json.loads(response.content.decode('windows-1251').encode('utf8'))

        logging.info(f"Updating eposelok plates...Got response {response.content.decode('utf-8')[:200]}...")
        plates = []
        # Process AllowedList1
        for item in data.get('AllowedList1', []):
            plates.append((item['Number'], item['Plate'], 'long-term'))

        # Process AllowedList2
        for item in data.get('AllowedList2', []):
            plates.append((item['Number'], item['Plate'], 'temp'))

        if plates:
            # Update database
            with sqlite3.connect(DATABASE) as conn:
                cursor = conn.cursor()
                # Clear existing long-term plates
                cursor.execute("DELETE FROM eposelok_plates")
                # Insert new ones
                cursor.executemany(
                    "INSERT INTO eposelok_plates (house_number, plate_number, plate_type, last_updated) VALUES (?, ?, ?, ?)",
                    [(house, plate, plate_type, datetime.now()) for house, plate, plate_type in plates]
                )
                conn.commit()
        logging.info(f"Updated {len(plates)} long-term plates at {datetime.now()}")
    except Exception as e:
        logging.info(f"Error updating long-term plates: {e}")


# Background task to update phone book
def update_contacts():
    try:
        logging.info("Updating contacts...")
        epos_contacts = []

        print(f'https://api.e-poselok.ru/cgi-bin/ids/resp.cgi?pid=143&action={action_id}')
        r = requests.get(f'https://api.e-poselok.ru/cgi-bin/ids/resp.cgi?pid=143&action={action_id}',
                         headers={'Accept': 'application/json'})

        data = json.loads(r.text, cls=LazyDecoder)

        houses = data['ArrayOfDomovladenie']['Domovladenie']
        for house in houses:
            for owner in house.get('Owners', []):
                for phone in owner.get('Phones', {}).get('string', []):
                    if phone and phone != '0':
                        epos_contacts.append({'house_number': house['Nomer'],
                                              'callerid': f"7{phone}",
                                              'owner_name': owner['Owner'].split(' '),
                                              'debt_sum': int(house['DeptSumma']) // 100})

        print(f'loaded {len(epos_contacts)} contacts')

        if epos_contacts:
            # Update database
            with sqlite3.connect(DATABASE) as conn:
                cursor = conn.cursor()
                # Clear existing long-term plates
                cursor.execute("DELETE FROM contacts")
                # Insert new ones
                cursor.executemany(
                    "INSERT INTO contacts (callerid, house_number, owner_last_name, owner_first_name, owner_fathers_name, debt_sum) VALUES (?, ?, ?, ?, ?, ?)",
                    [(contact['callerid'], contact['house_number'], contact['owner_name'][0],
                      contact['owner_name'][1] if len(contact['owner_name']) > 1 else '',
                      contact['owner_name'][2] if len(contact['owner_name']) > 2 else '', contact['debt_sum']) for
                     contact in epos_contacts]
                )
                conn.commit()
        logging.info(f"Updated {len(epos_contacts)} contacts at {datetime.now()}")
    except Exception as e:
        logging.info(f"Error updating contacts: {e}")


def refresh_temp_plates():
    socketio.emit('reload_temporary_plates')


def update_epos_temp_plates_history():
    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR IGNORE INTO eposelok_temp_plates_history (recdate, house_number, plate_number) "
            "SELECT date('now', 'localtime'), house_number, plate_number from eposelok_plates where plate_type = 'temp'")
        conn.commit()
    logging.info(f"Temporary plates history updated at {datetime.now()}")

def start_scheduled_tasks():
    global scheduler
    if scheduler is None:
        scheduler = BackgroundScheduler()
        # Update long-term plates every hour
        if is_prod:
            scheduler.add_job(update_eposelok_plates, 'interval', minutes=35)
            scheduler.add_job(update_contacts, 'interval', minutes=10)
            scheduler.add_job(load_all_domofon_logs, 'interval', minutes=10)
        scheduler.add_job(refresh_temp_plates, 'cron', hour=0, minute=1)
        scheduler.add_job(update_epos_temp_plates_history, 'cron', hour=23, minute=50)
        scheduler.start()


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/search', methods=['GET'])
def search_plates():
    search_term = request.args.get('term', '').strip()

    if len(search_term) < 3:
        return jsonify({'temporary': [], 'long_term': []})

    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()

        # Search temporary plates by plate number only
        cursor.execute('''
            SELECT house_number, plate_number, description 
            FROM temporary_plates 
            WHERE plate_number LIKE ?
              AND date(created_at) = date('now')
            ORDER BY created_at DESC
        ''', (f'%{search_term}%',))
        temp_results = cursor.fetchall()

        # Search long-term plates by plate number only
        cursor.execute('''
            SELECT house_number, plate_number
            FROM eposelok_plates 
            WHERE plate_number LIKE ?
        ''', (f'%{search_term}_%',))
        long_term_results = cursor.fetchall()

    # Format results
    temp_formatted = [{
        'house_number': row[0],
        'plate_number': row[1],
        'description': row[2],
        'type': 'temporary'
    } for row in temp_results]

    long_term_formatted = [{
        'house_number': row[0],
        'plate_number': row[1],
        'type': 'long-term'
    } for row in long_term_results]

    return jsonify({'temporary': temp_formatted, 'long_term': long_term_formatted})


@app.route('/search_callerid', methods=['GET'])
def search_callerid():
    search_term = request.args.get('callerid', '').strip().strip('+')

    if len(search_term) < 11:
        return jsonify({})

    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()

        # Search contacts
        cursor.execute('''
            SELECT house_number, owner_first_name || ' ' || owner_fathers_name as owner_short_name, debt_sum, owner_last_name || ' ' || owner_first_name || ' ' || owner_fathers_name as owner_full_name
            FROM contacts 
            WHERE callerid = ?
        ''', (f'{search_term}',))
        search_result = cursor.fetchone()

    if search_result:
        return jsonify({
            'house_number': search_result[0],
            'owner_short_name': search_result[1],
            'debt_sum': search_result[2],
            'owner_full_name': search_result[3]
        })
    else:
        return jsonify({})


@app.route('/check-caller', methods=['GET'])
def check_caller():
    callerid = request.args.get('callerid', '').strip()

    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()

        # Search contacts
        cursor.execute('''
            SELECT house_number, owner_first_name || ' ' || owner_fathers_name as owner_name, debt_sum
            FROM contacts 
            WHERE callerid = ?
        ''', (f'{callerid}',))
        search_result = cursor.fetchone()

    if search_result:
        socketio.emit('update_house_number', search_result[0])
        global house_number_from_last_call
        house_number_from_last_call = search_result[0]

        cursor.execute('''
                INSERT INTO phone_call_log (caller_id, house_number)
                VALUES (?, ?)
            ''', (callerid, house_number_from_last_call))
        conn.commit()

        if int(search_result[2]) < 60000:
            return "valid"
        else:
            return "debt"
    else:
        cursor.execute('''
                INSERT INTO phone_call_log (caller_id)
                VALUES (?)
            ''', (callerid, ))
        conn.commit()

        return "invalid"


@app.route('/update_house_number', methods=['GET'])
def update_house_number():
    house_number = request.args.get('house_number', '').strip()
    socketio.emit('update_house_number', house_number)

    return house_number


@app.route('/add_temporary', methods=['POST'])
def add_temporary_plate():
    house_number = request.form.get('house_number', '').strip()
    plate_number = request.form.get('plate_number', '').strip().upper()
    description = request.form.get('description', '').strip()

    if not house_number or not plate_number:
        return jsonify({'success': False, 'error': 'House number and plate number are required'})

    # Validate plate number is exactly 3 digits
    if not (plate_number.isdigit() and len(plate_number) >= 3):
        return jsonify({'success': False, 'error': 'Plate number must 3 digits or more'})

    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()
        try:
            # Explicitly specify columns to avoid any schema issues
            cursor.execute('''
                INSERT INTO temporary_plates (house_number, plate_number, description)
                VALUES (?, ?, ?)
            ''', (house_number, plate_number, description))
            conn.commit()

            socketio.emit('reload_temporary_plates')
            if not house_number_from_last_call or not (house_number.strip().strip('0') == house_number_from_last_call.strip().strip('0')):
                # send_message_telegram(f'⚠️ Выписан пропуск без звонка. Дом *{house_number}* № авто *{plate_number}* {"описание" if description else ""} *{description}*', TELEGRAM_CHAT_ID)
                # send_message_telegram(f'⚠️ Выписан пропуск без звонка. Дом *{house_number}* № авто *{plate_number}* {"описание" if description else ""} *{description}*', TELEGRAM_LOG_GROUP_CHAT_ID)
                msg1_thread = threading.Thread(target=send_message_max, args=(f'⚠️ Выписан пропуск без звонка. Дом **{house_number}** № авто **{plate_number}** {f"описание **{description}**" if description else ""}', MAX_CHAT_ID))
                msg1_thread.daemon = True
                msg1_thread.start()
                msg2_thread = threading.Thread(target=send_message_max, args=(f'⚠️ Выписан пропуск без звонка. Дом **{house_number}** № авто **{plate_number}** {f"описание **{description}**" if description else ""}', MAX_LOG_GROUP_CHAT_ID))
                msg2_thread.daemon = True
                msg2_thread.start()
            else:
                # send_message_telegram(f'Новый пропуск. Дом *{house_number}* № авто *{plate_number}* {"описание" if description else ""} *{description}*', TELEGRAM_LOG_GROUP_CHAT_ID)
                msg1_thread = threading.Thread(target=send_message_max, args=(
                    f'Новый пропуск. Дом **{house_number}** № авто **{plate_number}** {f"описание **{description}**" if description else ""}',
                    MAX_LOG_GROUP_CHAT_ID))
                msg1_thread.daemon = True
                msg1_thread.start()

            global last_plate_request
            print(last_plate_request)
            if last_plate_request['plate_num'] and plate_number in last_plate_request['plate_num']:
                check_plate_and_open_gate(last_plate_request['gate_id'], last_plate_request['camera_id'], last_plate_request['plate_num'])

            return jsonify({'success': True})
        except sqlite3.Error as e:
            return jsonify({'success': False, 'error': str(e)})


@app.route('/delete_temporary/<int:plate_id>', methods=['DELETE'])
def delete_temporary_plate(plate_id):
    try:
        with sqlite3.connect(DATABASE) as conn:
            cursor = conn.cursor()
            # First check if the plate exists
            cursor.execute('SELECT house_number, plate_number, description FROM temporary_plates WHERE id = ?', (plate_id,))
            temp_plate = cursor.fetchone()
            if not temp_plate:
                return jsonify({'success': False, 'error': 'Plate not found'}), 404

            # Delete the plate
            cursor.execute('DELETE FROM temporary_plates WHERE id = ?', (plate_id,))
            conn.commit()

            socketio.emit('reload_temporary_plates')

            #send_message_telegram(
            #    f'❌ Удален пропуск. Дом *{temp_plate[0]}* № авто *{temp_plate[1]}* {"описание" if temp_plate[2] else ""} *{temp_plate[2]}*',
            #    TELEGRAM_CHAT_ID)
            # send_message_telegram(
            #     f'❌ Удален пропуск. Дом *{temp_plate[0]}* № авто *{temp_plate[1]}* {"описание" if temp_plate[2] else ""} *{temp_plate[2]}*',
            #     TELEGRAM_LOG_GROUP_CHAT_ID)
            msg_thread = threading.Thread(target=send_message_max, args=(
                f'❌ Удален пропуск. Дом **{temp_plate[0]}** № авто **{temp_plate[1]}** {f"описание **{temp_plate[2]}**" if temp_plate[2] else ""}',
                MAX_LOG_GROUP_CHAT_ID))
            msg_thread.daemon = True
            msg_thread.start()

            # Verify deletion was successful
            cursor.execute('SELECT id FROM temporary_plates WHERE id = ?', (plate_id,))
            if cursor.fetchone():
                return jsonify({'success': False, 'error': 'Deletion failed'}), 500

            return jsonify({'success': True})
    except sqlite3.Error as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/get_temporary_plates')
def get_temporary_plates():
    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()
        cursor.execute(
            '''SELECT id, house_number, plate_number, description FROM temporary_plates WHERE date(created_at) = date('now') ORDER BY created_at DESC''')
        plates = cursor.fetchall()

    formatted = [{
        'id': row[0],
        'house_number': row[1],
        'plate_number': row[2],
        'description': row[3]
    } for row in plates]

    return jsonify({'plates': formatted})


@app.route('/api/gates', methods=['GET'])
def get_gates():
    return jsonify(GATES)


@app.route('/api/gates/<int:gate_id>', methods=['POST'])
def set_gate(gate_id):
    global is_prod
    global GATES
    if gate_id not in GATES:
        return jsonify({'success': False, 'error': 'Invalid gate ID'}), 400

    data = request.get_json()
    print(data)
    new_state = data.get('state')
    send_alert_message = data.get('send_alert_message', True)

    if new_state not in [True, False]:
        return jsonify({'success': False, 'error': 'Invalid state'}), 400

    # Make API call to physical gate controller
    if is_prod:
        try:
            if gate_id in (1, 2):
                relay_num = gate_id
                state_num = 1 if new_state else 0
                api_url = f"http://192.168.1.4/api/relay?relay={relay_num}&state={state_num}&token=santoriya123!"
                response = requests.get(api_url, timeout=3)
                response.raise_for_status()
            elif gate_id == 3:
                api_url = 'http://192.168.1.143:80/relay/1/open'
                session = requests.Session()
                session.auth = ('root', 'santoriya123')
                auth = session.post('http://192.168.1.143:80')
                response = session.put(api_url, timeout=3)
                logging.info(response)

                response.raise_for_status()
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500

    # Update gate state if API call succeeded
    if gate_id in (1, 2):
        GATES[gate_id]['state'] = new_state
        socketio.emit('gate_state_update', GATES)
    if new_state and gate_id in (1, 2):
        GATES[gate_id]['locked'] = True
    else:
        GATES[gate_id]['locked'] = False

    GATES[gate_id]['paused_for_message'] = False

    if new_state and send_alert_message and gate_id in (1, 2):
        log_manual_open(gate_id)
        event_proto_thread = threading.Thread(target=send_event_photo, args=(gate_id,))
        event_proto_thread.daemon = True
        event_proto_thread.start()
        smtp_thread = threading.Thread(target=send_camera_event_email, args=(gate_camera_ids[gate_id],))
        smtp_thread.daemon = True
        smtp_thread.start()


    return jsonify({'success': True, 'new_state': new_state})


@app.route('/api/update_temporary_plate', methods=['POST'])
def update_temporary_plate():
    data = request.get_json()
    temp_plate_id = data.get('temp_plate_id')
    full_plate_number = data.get('full_plate_number')

    if not temp_plate_id or not full_plate_number:
        return jsonify({'success': False, 'error': 'Missing parameters'}), 400

    try:
        with sqlite3.connect(DATABASE) as conn:
            cursor = conn.cursor()
            # Update the temporary plate with the full recognized number
            cursor.execute('''
                UPDATE temporary_plates 
                SET plate_number = ?
                WHERE id = ?
            ''', (full_plate_number, temp_plate_id))
            conn.commit()

            cursor.execute('''
                select house_number 
                from temporary_plates
                WHERE id = ?
            ''', (temp_plate_id,))
            temp_res = cursor.fetchone()

            tg_thread = threading.Thread(target=send_guest_message,
                                         args=(temp_res[0], full_plate_number))
            tg_thread.daemon = True
            tg_thread.start()

            socketio.emit('reload_temporary_plates')

            return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/gate/check_plate', methods=['POST'])
def check_plate():
    data = request.get_json()
    gate_id = data.get('gate_id')
    camera_id = data.get('camera_id')
    plate_num = data.get('plate_num')
    if camera_id in (1, 2):
        global last_plate_request
        last_plate_request = {
            'gate_id': gate_id,
            'camera_id': camera_id,
            'plate_num': plate_num
            }
    return check_plate_and_open_gate(gate_id, camera_id, plate_num)


def check_plate_and_open_gate(gate_id, camera_id, plate_num):
    house_number = None
    is_guest = False
    global GATES

    pattern = r'^.*(\d{3}\D{2}).*$'
    plate_num_short = re.sub(pattern, r'\1', plate_num)
    plate_num_full = plate_num
    if plate_num_short:
        plate_num = plate_num_short

    print(f'plate_num: {plate_num}')
    print(f'plate_num_short: {plate_num_short}')
    print(f'plate_num_full: {plate_num_full}')

    if not all([gate_id, camera_id, plate_num]):
        return jsonify({'success': False, 'error': 'Missing parameters'}), 400

    plate_num_digits = "".join(filter(lambda x: x.isdigit(), plate_num))[:3]
    message = 'Plate not found in database'

    # Search for plate in both tables
    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()
        access_granted = False
        source = None

        debt_amount = 0
        logging.info(f'searching {plate_num_digits}')

        cursor.execute('''
                SELECT 1
                 FROM plate_recognition_log
                WHERE plate_number LIKE ?
                  and camera_id = 4
                  and recognition_time > datetime('now', '-15 seconds')
                LIMIT 1
            ''', (f'%{plate_num_digits}_%',))

        if cursor.fetchone():
            message = 'Duplicate entry'
            logging.info('Duplicate entry')
        else:
            if camera_id == 4:
                access_granted = True
                source = 'free get out'

            if not access_granted:
                cursor.execute('''
                    SELECT house_number, plate_type FROM eposelok_plates 
                    WHERE plate_number LIKE ?
                    LIMIT 1
                ''', (f'%{plate_num}%',))
                eposelok_result = cursor.fetchone()
                if eposelok_result:
                    access_granted = True
                    source = 'e-poselok cache'
                    house_number = eposelok_result[0]
                    is_guest = (eposelok_result[1] == 'temp')
                    print(f'is_guest {is_guest}')
                logging.info(f'eposelok cache {plate_num} {access_granted}')

            if not access_granted:
                # Ищем временные пропуска, по которым уже был проезд и они были дополнены до полного номера
                cursor.execute('''
                   SELECT house_number
                     FROM temporary_plates
                    WHERE plate_number LIKE '%' || ? || '%'
                      AND date(created_at) = date('now')
                    LIMIT 1
                ''', (plate_num,))

                temp_result = cursor.fetchone()
                if temp_result:
                    access_granted = True
                    is_guest = True
                    source = 'temporary'
                    house_number = temp_result[0]
                logging.info(f'temporary full {plate_num} {access_granted}')

            if not access_granted:
                # Ищем временные пропуска по которым не было проезда, только по трем цифрам
                cursor.execute('''
                    SELECT id, plate_number, house_number, description FROM temporary_plates 
                    WHERE ? like '%' || plate_number || '_%'
                      AND date(created_at) = date('now')
                    ORDER BY created_at asc
                ''', (plate_num,))
                temp_results = cursor.fetchall()
                temp_result_count = len(temp_results)

                if temp_results and temp_result_count > 1 and camera_id in (1, 2, 3):
                    # Найдено более 1 пропуска, показываем охраннику форму для выбора пропуска
                    access_granted = False
                    source = 'temporary'
                    # Store all matching plates
                    matching_temporary_plates = [{
                        'id': row[0],
                        'plate_number': row[1],
                        'house_number': row[2],
                        'description': row[3]
                    } for row in temp_results]

                    popup_info = {
                        'plate_number_recognized': plate_num_full,
                        'matching_plates': matching_temporary_plates,
                        'gate_id': gate_id
                    }
                    logging.info(f'POPUP - Found {len(matching_temporary_plates)} matches')
                    socketio.emit('show_plate_popup', json.dumps(popup_info))

                if temp_results and temp_result_count == 1 and camera_id in (1, 2, 3):
                    # Найден 1 пропуск, дополняем его буквами и регионом и пропускаем
                    access_granted = True
                    source = 'temporary'
                    is_guest = True
                    house_number = temp_results[0][2]
                    cursor.execute('''
                        UPDATE temporary_plates 
                        SET plate_number = ?
                        WHERE id = ?
                    ''', (plate_num_full, temp_results[0][0]))
                    conn.commit()
                    logging.info(f'temporary short {plate_num_full}')

                    socketio.emit('reload_temporary_plates')

            if not access_granted:
                try:
                    response = requests.get(
                        f'https://api.e-poselok.ru/cgi-bin/cars/avtogate.cgi?pnam=santoriya&api=1&id=sant123&CamId=OGMyMDBhM2QtMThjMy00ODA5LTk2NzAtOGIzNGI5MzU2OGQz&plate={plate_num_full}')
                    access_granted = ('isallowaccess=1' in response.text)
                    is_guest = ('listtype=2' in response.text)
                    if access_granted:
                        house_number = response.text.split()[-1]
                    source = 'e-poselok'
                    logging.info(f'e-poselok {plate_num_full} {access_granted}')
                except Exception as e:
                    print(f'error on request to eposelok {str(e)}')
                    logging.info(f'error on request to eposelok {str(e)}')

            # Log the recognition attempt with debt info
            cursor.execute('''
                INSERT INTO plate_recognition_log 
                (plate_number, gate_id, camera_id, access_granted, source, house_number, is_guest)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (plate_num_full, gate_id, camera_id, access_granted, source, house_number, is_guest))
            conn.commit()

            global plates_with_message_received
            global plates_with_tg_message_sent
            global is_prod

            if GATES[gate_id]['locked']:
                logging.info(f'Gate {gate_id} locked! Aborting')

            if GATES[gate_id]['paused_for_message']:
                logging.info(f'Gate {gate_id} paused for message! Aborting')

            if access_granted and not GATES[gate_id]['locked'] \
                    and not GATES[gate_id]['paused_for_message'] and not is_prod:
                if is_guest and plate_num not in plates_with_tg_message_sent:
                    print(f'call send_telegram_guest_message {house_number} {plate_num_full}')
                    plates_with_tg_message_sent.append(plate_num)
                    tg_thread = threading.Thread(target=send_guest_message,
                                                 args=(house_number, plate_num_full))
                    tg_thread.daemon = True
                    tg_thread.start()
                return jsonify({
                    'success': True,
                    'access_granted': True,
                    'gate_opened': True,
                    'source': source,
                    'debt_amount': debt_amount,
                    'delay_seconds': 0
                })
            if access_granted and not GATES[gate_id]['locked'] \
                    and not GATES[gate_id]['paused_for_message'] and is_prod and camera_id in (1, 2, 3):
                # Calculate delay based on debt
                delay_seconds = 0

                # Check debt for this house
                cursor.execute('''
                    SELECT debt_sum FROM contacts 
                    WHERE house_number = ?
                    LIMIT 1
                ''', (house_number,))
                debt_result = cursor.fetchone()
                print(debt_result)
                if debt_result:
                    debt_amount = debt_result[0]
                logging.info(f'House {house_number} debt: {debt_amount}')

                led_msg_type = 1 # 1 -- сообщение про долги, 2 -- сообщение про голосование
                if debt_amount > 140000 and plate_num not in plates_with_message_received and gate_id == 1:
                    delay_seconds = 5
                    led_msg_type = 1
                    plates_with_message_received.append(plate_num)
                    logging.info(f'Applying {delay_seconds} second delay for debt: {debt_amount}')
                    GATES[gate_id]['paused_for_message'] = True

                if house_number in no_vote_list and plate_num not in plates_with_message_received and gate_id == 1:
                    delay_seconds = 5
                    led_msg_type = 2
                    logging.info(f'Applying {delay_seconds} second delay for vote')
                    GATES[gate_id]['paused_for_message'] = True

#                if house_number == '175' and plate_num not in plates_with_message_received and gate_id == 1:
#                    delay_seconds = 5
#                    led_msg_type = 175
#                    logging.info(f'Applying {delay_seconds} second delay for 175')
#                    GATES[gate_id]['paused_for_message'] = True

                logging.info(f'before opening')

                # Open the gate with possible delay
                try:
                    def open_gate_with_delay(gate_id, delay, msg_type=1):
                        if delay > 0 and msg_type == 1:
                            time.sleep(2)
                            try:
                                requests.get(f"http://192.168.1.116:5000/showPayDebt?duration={delay}", timeout=1)
                            except Exception as e:
                                logging.info(f'Error making request to LED screen: {e}')
                            time.sleep(delay)

                        if delay > 0 and msg_type == 2:
                            time.sleep(2)
                            try:
                                requests.get(f"http://192.168.1.116:5000/showVote", timeout=1)
                            except Exception as e:
                                logging.info(f'Error making vote request to LED screen: {e}')
                            time.sleep(delay)

#                        if delay > 0 and msg_type == 175:
#                            time.sleep(2)
#                            try:
#                                requests.get(f"http://192.168.1.116:5000/show175", timeout=1)
#                            except Exception as e:
#                                logging.info(f'Error making vote request to LED screen 175: {e}')
#                            time.sleep(delay)
                        # Open gate
                        api_url = f"http://192.168.1.4/api/relay?relay={gate_id}&state=1&token=santoriya123!"
                        requests.get(api_url, timeout=3)
                        logging.info(f'Gate {gate_id} opened after {delay} second delay')
                        global GATES
                        GATES[gate_id]['paused_for_message'] = False

                        # Schedule gate closure after 6 seconds
                        def close_gate(gate_id):
                            global GATES
                            if not GATES[gate_id]['locked']:
                                close_url = f"http://192.168.1.4/api/relay?relay={gate_id}&state=0&token=santoriya123!"
                                requests.get(close_url, timeout=3)
                                logging.info(f'Gate {gate_id} closed after delay')

                        if TIMERS[gate_id]:
                            TIMERS[gate_id].cancel()

                        TIMERS[gate_id] = threading.Timer(6, close_gate, args=[gate_id])
                        TIMERS[gate_id].start()

                    # Start the delayed gate opening
                    gate_thread = threading.Thread(target=open_gate_with_delay, args=(gate_id, delay_seconds, led_msg_type))
                    gate_thread.daemon = True
                    gate_thread.start()

                    if is_guest and plate_num not in plates_with_tg_message_sent:
                        print(f'call send_telegram_guest_message {house_number} {plate_num_full}')
                        plates_with_tg_message_sent.append(plate_num)
                        tg_thread = threading.Thread(target=send_guest_message, args=(house_number, plate_num_full))
                        tg_thread.daemon = True
                        tg_thread.start()

                    return jsonify({
                        'success': True,
                        'access_granted': True,
                        'gate_opened': True,
                        'source': source,
                        'debt_amount': debt_amount,
                        'delay_seconds': delay_seconds
                    })

                except Exception as e:
                    return jsonify({
                        'success': False,
                        'error': f"Gate control error: {str(e)}",
                        'access_granted': True,
                        'source': source,
                        'debt_amount': debt_amount
                    }), 500

    return jsonify({
        'success': True,
        'access_granted': False,
        'message': message,
        'debt_amount': debt_amount
    })


@app.route('/api/gate/check_lock', methods=['GET'])
def check_lock():
    gate_id = request.args.get('gate_id')

    if not gate_id or gate_id not in ('1', '2'):
        return jsonify({'success': False, 'error': f'Wrong parameter {gate_id}'}), 400

    return jsonify({'success': True, 'locked': GATES[int(gate_id)]['locked']}), 400


@app.route('/plate_logs')
def plate_logs_page():
    return render_template('plate_logs.html')


@app.route('/api/plate_logs')
def get_plate_logs():
    plate_filter = request.args.get('plate_filter', '').strip()

    with sqlite3.connect(DATABASE) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        if plate_filter:
            cursor.execute('''
                SELECT id,
                plate_number,
                gate_id,
                camera_id,
                DATETIME(recognition_time , 'localtime') as recognition_time,
                access_granted,
                source
                 FROM plate_recognition_log
                WHERE plate_number LIKE ?
                ORDER BY recognition_time DESC
                LIMIT 500
            ''', (f'%{plate_filter}_%',))
        else:
            cursor.execute('''
                SELECT  id,
                plate_number,
                gate_id,
                camera_id,
                DATETIME(recognition_time , 'localtime') as recognition_time,
                access_granted,
                source
                FROM plate_recognition_log
                ORDER BY recognition_time DESC
                LIMIT 500
            ''')

        logs = [dict(row) for row in cursor.fetchall()]

    return jsonify({'logs': logs})


@app.route('/temporary_plates')
def temporary_plates_page():
    return render_template('temporary_plates.html')


@app.route('/admin')
def admin_page():
    return render_template('admin.html')


@app.route('/mobile')
def mobile_page():
    return render_template('mobile.html')


@app.route('/api/temporary_plates')
def get_filtered_temporary_plates():
    plate_filter = request.args.get('plate_filter', '').strip()
    house_filter = request.args.get('house_filter', '').strip()

    with sqlite3.connect(DATABASE) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        query = '''
            SELECT id, house_number, plate_number, description, datetime(created_at, 'localtime') as created_at 
            FROM temporary_plates 
            WHERE 1=1
        '''
        params = []

        if plate_filter:
            query += ' AND plate_number LIKE ?'
            params.append(f'%{plate_filter}%')

        if house_filter:
            query += ' AND house_number LIKE ?'
            params.append(f'%{house_filter}%')

        query += ' ORDER BY created_at DESC LIMIT 500'

        cursor.execute(query, params)
        plates = [dict(row) for row in cursor.fetchall()]

    return jsonify({'plates': plates})


def log_manual_open(gate_id):
    if gate_id:
        with sqlite3.connect(DATABASE) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO manual_open_events (gate_id)
                VALUES (?)
            ''', (gate_id,))
            conn.commit()


@app.route('/manual_open_history')
def manual_open_history():
    return render_template('manual_open_history.html')


@app.route('/api/manual_open_history')
def get_manual_open_history():
    date_from = request.args.get('date_from')
    date_to = request.args.get('date_to')
    gate_id = request.args.get('gate_id')

    query = '''
        SELECT id, case when gate_id = 1 then 'Въезд' when gate_id = 2 then 'Выезд' else 'Калитка' end as gate_name, datetime(open_time, 'localtime') as open_time
        FROM manual_open_events
        WHERE 1=1
    '''
    params = []

    if date_from:
        query += ' AND date(open_time) >= ?'
        params.append(date_from)

    if date_to:
        query += ' AND date(open_time) <= ?'
        params.append(date_to)

    if gate_id:
        query += ' AND gate_id = ?'
        params.append(gate_id)

    query += ' ORDER BY open_time DESC LIMIT 500'

    with sqlite3.connect(DATABASE) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(query, params)
        events = [dict(row) for row in cursor.fetchall()]

    return jsonify({'events': events})


@app.route('/event')
def process_event():
    gate_id = request.args.get('event_type')
    if not gate_id or not gate_id.isdigit():
        return {'error': 'Invalid or missing event_type parameter'}, 400
    send_event_photo(int(gate_id))
    return jsonify({'result': 200})


@socketio.on('connect')
def handle_connect():
    # Send current state to newly connected client
    global GATES
    emit('gate_state_update', GATES)


if __name__ == '__main__':
    init_db()
    start_scheduled_tasks()
    app.run(debug=True, host='0.0.0.0')