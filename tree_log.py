import os

def generate_tree(root_path, prefix=""):
    entries = sorted(os.listdir(root_path))
    tree_str = ""
    for idx, name in enumerate(entries):
        path = os.path.join(root_path, name)
        connector = "└─ " if idx == len(entries) - 1 else "├─ "
        tree_str += prefix + connector + name
        if os.path.isdir(path):
            tree_str += "/\n"
            extension = "   " if idx == len(entries) - 1 else "│  "
            tree_str += generate_tree(path, prefix + extension)
        else:
            tree_str += "\n"
    return tree_str

if __name__ == "__main__":
    ROOT = os.path.abspath(os.path.dirname(__file__))  # çalıştırdığın dizin
    project_name = os.path.basename(ROOT)
    print(f"{project_name}/")
    print(generate_tree(ROOT))
