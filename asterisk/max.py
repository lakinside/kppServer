import requests


MAX_BOT_TOKEN = 'f9LHodD0cOIPGDjVfSfl8CG0rjte1WUUypGFwMSfP2YOCxqybZwyA_Sm664A1lUI9fUUDfBTn4JiYLOtHIW9'
BASE_URL = "https://platform-api.max.ru"

def send_message_max(text: str, chat_id: int) -> dict:
    url = f"{BASE_URL}/messages?chat_id={chat_id}"

    headers = {
        "Authorization": MAX_BOT_TOKEN,
        "Content-Type": "application/json"
    }

    response = requests.post(url, headers=headers, json={
        "text": text,
        "format": "markdown"
    })
    response.raise_for_status()
    return response.json()

# Использование
#result = send_message(123456789, "Ваш заказ #1001 отправлен!")

def upload_and_send_file_max(chat_id: int, file_path: str, file_type: str = 'file', caption: str = ''):
    # Шаг 1: загрузить файл
    headers = {
        "Authorization": MAX_BOT_TOKEN,
        "Content-Type": "application/json"
    }

    upload_url = f"{BASE_URL}/uploads?type={file_type}"
    upload_link_result = requests.post(upload_url, headers=headers)
    upload_link = upload_link_result.json()['url']

    print(f'GOT LINK {upload_link}')

    headers = {
        "Authorization": MAX_BOT_TOKEN,
        "Content-Type": "multipart/form-data"
    }

    with open(file_path, "rb") as f:
        upload_resp = requests.post(upload_link, headers=headers, files={"data": f})

    print(f'GOT RESPONSE {upload_resp.json()}')
    upload_token = upload_resp.json()['token']

    print(f'GOT TOKEN {upload_token}')

    # Шаг 2: отправить сообщение с вложением
    send_url = f"{BASE_URL}/messages?access_token={MAX_BOT_TOKEN}"
    requests.post(send_url, json={
        "chat_id": chat_id,
        "text": caption,
        "attachments": [
            {"type": file_type, "payload": {"token": upload_token}}
        ],
    })


#upload_and_send_file(123456789, "/tmp/report.pdf", "Отчёт за январь")