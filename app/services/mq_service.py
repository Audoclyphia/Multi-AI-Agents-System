import pika
import json
import os
import logging
from typing import Callable, Dict, Any

logger = logging.getLogger(__name__)

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://localhost")
TASK_QUEUE = "ai_doc_tasks"   # We listen here
RESULT_QUEUE = "ai_doc_results" # We publish here

class RabbitMQService:
    def __init__(self):
        self.url = RABBITMQ_URL
        self.connection = None
        self.channel = None

    def connect(self):
        if not self.connection or self.connection.is_closed:
            params = pika.URLParameters(self.url)
            self.connection = pika.BlockingConnection(params)
            self.channel = self.connection.channel()
            
            # Assert queues exist (durable=True matches Node.js)
            self.channel.queue_declare(queue=TASK_QUEUE, durable=True)
            self.channel.queue_declare(queue=RESULT_QUEUE, durable=True)
            
            # Fair dispatch (matches Node.js prefetch)
            self.channel.basic_qos(prefetch_count=1)
            logger.info("✅ Connected to RabbitMQ")

    def publish_result(self, data: Dict[str, Any]):
        """Publishes the finished AI work back to Node.js"""
        try:
            if not self.channel:
                self.connect()

            self.channel.basic_publish(
                exchange='',
                routing_key=RESULT_QUEUE,
                body=json.dumps(data),
                properties=pika.BasicProperties(
                    delivery_mode=2,  # make message persistent
                )
            )
            logger.info(f"📤 Sent results to {RESULT_QUEUE}")
        except Exception as e:
            logger.error(f"❌ Failed to publish result: {e}")
            # Reconnect logic could go here

    def start_consuming(self, handler: Callable):
        """
        Starts the blocking consumer loop.
        :param handler: A function that takes (data: dict) and returns (result: dict)
        """
        try:
            self.connect()
            logger.info(f"📥 Waiting for tasks in {TASK_QUEUE}...")

            def on_message(ch, method, properties, body):
                try:
                    payload = json.loads(body)
                    logger.info("⚡ Received Task")
                    
                    # 1. Run the Business Logic
                    result = handler(payload)
                    
                    # 2. Publish the Result back to Node.js
                    if result:
                        self.publish_result(result)

                    # 3. Acknowledge (Ack)
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                    
                except Exception as e:
                    logger.error(f"❌ Error processing message: {e}")
                    # In production, you might want to Nack or send to Dead Letter Queue
                    # ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
                    ch.basic_ack(delivery_tag=method.delivery_tag) # Ack to prevent loop for now

            self.channel.basic_consume(queue=TASK_QUEUE, on_message_callback=on_message)
            self.channel.start_consuming()
            
        except KeyboardInterrupt:
            self.channel.stop_consuming()
        except Exception as e:
            logger.error(f"❌ Connection lost: {e}")

mq_service = RabbitMQService()