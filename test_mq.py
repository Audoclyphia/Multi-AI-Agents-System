import pika
import json

connection = pika.BlockingConnection(pika.URLParameters('amqp://guest:guest@localhost:5672/'))
channel = connection.channel()

message = {
    "task_type": "INITIALIZE",
    "installation_id": 12345,
    "repository": {
        "name": "test-repo",
        "full_name": "user/test-repo",
        "description": "Test repository",
        "language": "Python",
        "default_branch": "main"
    },
    "structure": [],
    "key_files": {
        "test.py": "def hello():\n    print('Hello World')"
    },
    "package_info": {}
}

channel.basic_publish(
    exchange='',
    routing_key='ai_doc_tasks',
    body=json.dumps(message),
    properties=pika.BasicProperties(delivery_mode=2)
)

print("✅ Message sent!")
connection.close()