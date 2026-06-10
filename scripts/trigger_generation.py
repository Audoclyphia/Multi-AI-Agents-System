#!/usr/bin/env python3
"""Trigger documentation generation for a repository via RabbitMQ."""

import sys
import os
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone

# Add project root
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv()

from app.infrastructure.messaging.rabbitmq.service import get_mq_service
from app.infrastructure.protobuf.generated import documentation_service_pb2 as pb


def trigger_generation(repo_owner: str, repo_name: str, task_type: str = "initialize", enable_comments: bool = False):
    """
    Trigger documentation generation by publishing a task to RabbitMQ.
    
    Args:
        repo_owner: GitHub repo owner (e.g., 'AbanobEssam19')
        repo_name: GitHub repo name (e.g., 'Test_LMS')
        task_type: 'initialize' or 'update'
        enable_comments: Whether to enable inline comment generation (slower)
    """
    mq = get_mq_service()
    mq.connect()
    
    task_id = str(uuid4())
    repo_full_name = f"{repo_owner}/{repo_name}"
    
    print(f"🚀 Triggering {task_type} generation for: {repo_full_name}")
    print(f"   Task ID: {task_id}")
    print(f"   Comments: {'enabled' if enable_comments else 'disabled'}")
    
    # Create task metadata
    metadata = pb.TaskMetadata(
        task_id=task_id,
        correlation_id=f"manual-trigger-{task_id[:8]}",
        task_type=pb.TaskMetadata.TaskType.INITIALIZE if task_type == "initialize" else pb.TaskMetadata.TaskType.UPDATE,
        source_service="manual-script",
        created_at=int(datetime.now(timezone.utc).timestamp()),
        priority=5,
    )
    
    # Create repository info
    repository = pb.Repository(
        owner=repo_owner,
        name=repo_name,
        full_name=repo_full_name,
        description=f"Documentation generation for {repo_name}",
        default_branch="main",
        clone_url=f"https://github.com/{repo_full_name}.git",
        html_url=f"https://github.com/{repo_full_name}",
    )
    
    # Create config with agent settings
    config_map = metadata.config
    config_map["repo_id"].string_value = repo_full_name
    config_map["has_api"].bool_value = True
    config_map["has_cli"].bool_value = False
    config_map["has_tests"].bool_value = True
    
    # Agent configs (as nested Struct)
    agent_configs = config_map["agent_configs"].struct_value
    
    readme_config = agent_configs.fields["readme"].struct_value
    readme_config.fields["enabled"].bool_value = True
    
    api_config = agent_configs.fields["api"].struct_value
    api_config.fields["enabled"].bool_value = True
    
    uml_config = agent_configs.fields["uml"].struct_value
    uml_config.fields["enabled"].bool_value = True
    
    comments_config = agent_configs.fields["comments"].struct_value
    comments_config.fields["enabled"].bool_value = enable_comments
    
    # Create the task based on type
    if task_type == "initialize":
        task = pb.InitializeTask(
            metadata=metadata,
            repository=repository,
            installation_id="manual-installation",
        )
        wrapper = pb.TaskWrapper(initialize_task=task)
    else:
        task = pb.UpdateTask(
            metadata=metadata,
            repository=repository,
            installation_id="manual-installation",
        )
        task.commit_message.append("Manual update trigger")
        wrapper = pb.TaskWrapper(update_task=task)
    
    # Serialize and publish
    try:
        payload = wrapper.SerializeToString()
        
        import pika
        mq._ensure_connected()
        mq.publish_channel.basic_publish(
            exchange='',
            routing_key=mq.settings.input_queue,
            body=payload,
            properties=pika.BasicProperties(
                delivery_mode=2,  # Persistent
                content_type='application/x-protobuf',
                correlation_id=metadata.correlation_id,
            )
        )
        
        print(f"✅ Task published successfully!")
        print(f"\n📝 Next steps:")
        print(f"   1. Watch app/main.py logs for progress")
        print(f"   2. Artifacts will be in: tests/artifacts/orchestrator/{repo_owner}__{repo_name}/")
        print(f"   3. After generation completes, export KG:")
        print(f"      python scripts/export_eval_context.py --repo-name \"{repo_full_name}\" \\")
        print(f"        --artifact-dir \"tests/artifacts/orchestrator/{repo_owner}__{repo_name}\"")
        print(f"   4. Run evaluation:")
        print(f"      python -m evals.run_evals --repo-filter {repo_name}")
        
    except Exception as e:
        print(f"❌ Failed to publish task: {e}")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        mq.disconnect()
    
    return 0


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Trigger documentation generation via RabbitMQ")
    parser.add_argument("--owner", required=True, help="GitHub repo owner (e.g., AbanobEssam19)")
    parser.add_argument("--repo", required=True, help="GitHub repo name (e.g., Test_LMS)")
    parser.add_argument("--type", default="initialize", choices=["initialize", "update"], 
                       help="Task type: initialize (full) or update (incremental)")
    parser.add_argument("--enable-comments", action="store_true",
                       help="Enable inline comment generation (slower, not needed for eval)")
    
    args = parser.parse_args()
    
    exit_code = trigger_generation(args.owner, args.repo, args.type, args.enable_comments)
    sys.exit(exit_code)
