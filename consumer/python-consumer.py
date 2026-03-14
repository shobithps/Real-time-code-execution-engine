import pika
import requests
import json
import logging
import os
import time
from executor import run_code_in_container

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("pythonConsumer")

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "coderunner")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "")
QUEUE_NAME = "python-queue"
API_URL = "http://producer:8000/submit-result"


def on_message(ch, method, _properties, body):
    data = json.loads(body)
    logger.info(f"Received request: {data['request_id']}")

    result = run_code_in_container("python", data["code"], data.get("input_data", ""))

    payload = {
        "request_id": data["request_id"],
        "language": "python",
        "output": result,
        "status": "completed",
    }

    try:
        res = requests.post(API_URL, json=payload)
        logger.info(f"Result sent: {res.status_code}")
    except Exception as e:
        logger.error(f"Failed to POST result: {e}")

    ch.basic_ack(delivery_tag=method.delivery_tag)


def main():
    while True:
        try:
            credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
            connection = pika.BlockingConnection(
                pika.ConnectionParameters(host=RABBITMQ_HOST, credentials=credentials)
            )
            channel = connection.channel()
            channel.queue_declare(queue=QUEUE_NAME, durable=True)
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue=QUEUE_NAME, on_message_callback=on_message)

            logger.info("Python Consumer started. Listening for messages...")
            channel.start_consuming()
        except pika.exceptions.AMQPConnectionError as e:
            logger.warning(f"RabbitMQ connection lost: {e}. Reconnecting in 5s...")
            time.sleep(5)
        except KeyboardInterrupt:
            logger.info("Shutting down...")
            break


if __name__ == "__main__":
    main()
