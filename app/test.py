import os
from pathlib import Path

current_dir = Path(__file__).parent
app_dir = current_dir.parent
directory_path = app_dir / "app/data"


documents = []

for filename in os.listdir(directory_path):
    if filename.endswith(".py"):
        with open(os.path.join(directory_path, filename), "r", encoding="utf-8") as file:
            documents.append({"id": filename, "text": file.read()})

readme = []

readmePath = app_dir / "app/readme"

for filename in os.listdir(readmePath):
    with open(os.path.join(readmePath, filename), "r", encoding="utf-8") as file:
        readme.append({"id": filename, "text": file.read()})

from graphs.main_graph import create_main_workflow

fun = create_main_workflow(documents, readme)

result = fun.invoke({
    "repository_url": "XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX",
    "repository_path": "/path/to/repo",
    "repository_name": "repo",
    "repository_description": "A sample repository",
    "existing_readme_files": [],
    "code_interpreter_state": None,
    "doc_synthesizer_state": None,
    "current_agent": "code_interpreter",
    "completed_agents": [],
    "final_output": {},
    "error": None
})

print(result)