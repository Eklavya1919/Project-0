import os

# Project structure
structure = {
        "app.py": "",
        "database.py": "",
        "requirements.txt": "",
        "uploads": {},
        "static": {
            "style.css": ""
        },
        "templates": {
            "base.html": "",
            "login.html": "",
            "dashboard.html": "",
            "ai_settings.html": "",
            "rag_manage.html": "",
            "playground.html": "",
            "index.html": ""
        }
    }


def create_structure(base_path, structure):
    for name, content in structure.items():
        path = os.path.join(base_path, name)
        
        if isinstance(content, dict):
            os.makedirs(path, exist_ok=True)
            create_structure(path, content)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)

if __name__ == "__main__":
    create_structure(".", structure)
    print("Project structure created successfully!")