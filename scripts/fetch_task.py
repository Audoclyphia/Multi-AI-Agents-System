import pika
import sys
import os
import argparse

# Add parent dir to path so we can import from app
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.config.settings import get_settings

def fetch_first_task(output_path: str):
    settings = get_settings().rabbitmq
    params = pika.URLParameters(settings.url)
    connection = pika.BlockingConnection(params)
    channel = connection.channel()

    # ensure queue exists just in case
    channel.queue_declare(queue=settings.input_queue, durable=True, passive=False)

    print(f"Checking queue '{settings.input_queue}' for tasks...")
    method_frame, header_frame, body = channel.basic_get(queue=settings.input_queue, auto_ack=False)

    if method_frame:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        print(f"Got task! Saving {len(body)} bytes to {output_path}...")
        with open(output_path, "wb") as f:
            f.write(body)

        # Nack and requeue so the message isn't lost from the queue
        channel.basic_nack(delivery_tag=method_frame.delivery_tag, requeue=True)
        print("Task saved locally and requeued to RabbitMQ.")
    else:
        print("No messages in queue.")

    connection.close()

if __name__ == "__main__":
    default_output = os.path.join(os.path.dirname(__file__), '..', 'local tasks', 'local_task_payload.bin')

    parser = argparse.ArgumentParser(description="Fetch the first task from RabbitMQ and save it locally.")
    parser.add_argument(
        "-o", "--output",
        default=os.path.normpath(default_output),
        help="Path to save the binary task payload (default: 'local tasks/local_task_payload.bin')"
    )
    args = parser.parse_args()

    fetch_first_task(args.output)
