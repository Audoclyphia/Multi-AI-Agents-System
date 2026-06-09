import os
import json

def fix_json_output():
    local_tasks_dir = os.path.join(os.path.dirname(__file__), '..', 'local tasks')
    json_path = os.path.join(local_tasks_dir, 'local_task_output.json')
    generated_dir = os.path.join(local_tasks_dir, 'generated_files')
    
    if not os.path.exists(json_path):
        print(f"File not found: {json_path}")
        return
        
    print(f"Reading {json_path}...")
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
        
    if "generated_files" not in data:
        print("No 'generated_files' found in the JSON.")
        return
        
    os.makedirs(generated_dir, exist_ok=True)
    
    files_fixed = 0
    for f_dict in data["generated_files"]:
        if "content" in f_dict:
            file_path = f_dict.get("path", f"file_{files_fixed}.txt")
            safe_path = file_path.replace('/', '_').replace('\\', '_')
            full_save_path = os.path.join(generated_dir, safe_path)
            
            # Save the raw content to a real file
            content = f_dict.pop("content")
            with open(full_save_path, "w", encoding="utf-8") as out_f:
                out_f.write(content if content else "")
                
            # Update the dictionary
            f_dict["saved_at"] = full_save_path
            files_fixed += 1
            print(f"Extracted: {safe_path} -> {full_save_path}")
            
    if files_fixed > 0:
        print(f"Rewriting {json_path} to remove raw content and fix unicode encoding...")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print("Done!")
    else:
        print("No files needed fixing (content fields were already removed).")

if __name__ == "__main__":
    fix_json_output()
