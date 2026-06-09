import asyncio
import os
import json
import sys
import argparse

# Add parent dir to path so we can import from app
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.main import WorkflowRuntime
from app.infrastructure.messaging.rabbitmq.service import get_mq_service
from app.domain.entities.documentation import DocumentationFile
from app.config.logging import setup_logging

# Initialize logging so all agent logs are visible in the console
setup_logging()

async def run_local(input_path: str, output_dir: str):
    mq_service = get_mq_service()

    os.makedirs(output_dir, exist_ok=True)

    if not os.path.exists(input_path):
        print(f"Input payload not found: {input_path}")
        print("Run fetch_task.py first to save a task from RabbitMQ.")
        return

    print(f"Reading payload from {input_path}...")
    with open(input_path, "rb") as f:
        body = f.read()

    print("Parsing task...")
    try:
        wrapper = mq_service._parse_task_wrapper(body)
        # Note: We pass None for correlation_id as it was from message properties which we didn't save,
        # but that's fine for local execution.
        task = mq_service._task_from_protobuf(wrapper, correlation_id=None)
    except Exception as e:
        print(f"Failed to parse task: {e}")
        return

    print(f"Running task {task.task_id} for repo {task.repository.full_name}...")
    runtime = WorkflowRuntime()
    try:
        result = await runtime._run_task_async(task)
    except Exception as e:
        print(f"Error during task execution: {e}")
        import traceback
        traceback.print_exc()
        return

    output_file = os.path.join(output_dir, "local_task_output.json")
    print(f"Task finished. Saving output to {output_file}...")

    # Result contains generated_files, status, etc.
    output = {
        "status": result["status"].name if hasattr(result["status"], "name") else str(result["status"]),
        "repo_id": result.get("repo_id"),
        "project_id": result.get("project_id"),
        "errors": result.get("errors", []),
        "generated_files": []
    }

    generated_dir = os.path.join(output_dir, "generated_files")
    os.makedirs(generated_dir, exist_ok=True)

    for f in result.get("generated_files", []):
        # Save actual file content to disk
        safe_path = f.path.replace('/', '_').replace('\\', '_')
        file_path = os.path.join(generated_dir, safe_path)
        with open(file_path, "w", encoding="utf-8") as out_f:
            out_f.write(f.content if f.content else "")

        f_dict = {
            "path": f.path,
            "doc_type": f.doc_type.name if hasattr(f.doc_type, "name") else str(f.doc_type),
            "format": f.format.name if hasattr(f.format, "name") else str(f.format),
            "content_length": len(f.content) if f.content else 0,
            "saved_at": file_path,
            "is_main_readme": getattr(f, "is_main_readme", False),
            "metadata": f.metadata
        }
        output["generated_files"].append(f_dict)

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Done! Summary saved to {output_file}")
    print(f"Generated files saved in: {generated_dir}")

if __name__ == "__main__":
    _scripts_dir = os.path.dirname(__file__)
    _default_input = os.path.normpath(os.path.join(_scripts_dir, '..', 'local tasks', 'local_task_payload.bin'))
    _default_output = os.path.normpath(os.path.join(_scripts_dir, '..', 'local tasks'))

    parser = argparse.ArgumentParser(description="Run the multi-agent system on a locally saved task payload.")
    parser.add_argument(
        "-i", "--input",
        default=_default_input,
        help="Path to the binary task payload file (default: 'local tasks/local_task_payload.bin')"
    )
    parser.add_argument(
        "-o", "--output",
        default=_default_output,
        help="Directory to write the output JSON and generated files (default: 'local tasks/')"
    )
    args = parser.parse_args()

    asyncio.run(run_local(args.input, args.output))
