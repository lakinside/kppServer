#!/var/lib/asterisk/asterisk-server/bin/python3
# coding=utf8

import sys
import requests
import os
import time
import logging
from datetime import datetime
import uuid
from max import *

# Configuration
BOT_TOKEN = "...I"
CHAT_ID = "-5999999"

MAX_CHAT_ID = "-9999999999"

# Setup logging
def setup_logging():
    log_dir = "/var/lib/asterisk/asterisk-server"
    log_file = os.path.join(log_dir, "telegram_bot.log")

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



def send_to_telegram(caller_id, sms_text):
    """Send audio file to Telegram with detailed logging"""
    try:

        send_message_max(f'SMS от **{caller_id}:**\n\n{sms_text}', MAX_CHAT_ID)

        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

        data = {'chat_id': CHAT_ID,
                'text': f'SMS от *{caller_id}:*\n\n{sms_text}',
                'parse_mode': 'Markdown'}

        logging.info("Sending request to Telegram API...")
        response = requests.post(url, json=data, headers={"Content-Type": "application/json"})

        return True

        response.raise_for_status()

    except requests.exceptions.Timeout:
        logging.error("Telegram API request timed out after 30 seconds")
    except requests.exceptions.ConnectionError as e:
        logging.error(f"Connection error to Telegram API: {e}")
    except requests.exceptions.HTTPError as e:
        logging.error(f"HTTP error from Telegram API: {e}")
        if hasattr(e.response, 'text'):
            logging.error(f"Response text: {e.response.text}")
    except Exception as e:
        logging.error(f"Unexpected error sending to Telegram: {e}")

    return False



def main():
    # Setup logging first
    if not setup_logging():
        print("ERROR: Failed to setup logging")
        return

    logging.info("=" * 50)
    logging.info("Telegram bot script started")
    logging.info(f"Arguments received: {sys.argv}")

    if len(sys.argv) != 3:
        logging.error(f"Invalid number of arguments. Expected 2, got {len(sys.argv) - 1}")
        logging.error("Usage: telegram-sms.py <caller_id> <sms text>")
        return

    caller_id, sms_text = sys.argv[1], sys.argv[2]

    logging.info(f"Processing: caller={caller_id}, sms text={sms_text}")

    # Send to Telegram
    success = send_to_telegram(caller_id, sms_text)

    if success:
        logging.info("✅ Script completed successfully")
    else:
        logging.error("❌ Script failed completely")

    logging.info("Telegram bot script finished")
    logging.info("=" * 50)


if __name__ == "__main__":
    main()