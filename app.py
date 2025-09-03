#!/usr/bin/env python3
"""
Universal GitHub Repo Runner
- Input: user/repo OR a search query (if no slash)
- Clones repo, detects project type, installs deps, and attempts to run it.
Notes:
- Requires system 'git' installed and accessible in PATH.
- For Node.js projects you need 'npm' installed.
- For Java projects you need Maven/Gradle installed.
- For compiling C/C++ you need compilers (gcc/g++).
- Optionally set GITHUB_TOKEN env var to increase GitHub API rate limits.
"""
import os
import sys
import shutil
import stat
import subprocess
import json
import time
import requests

from pathlib import Path
from typing import Optional

# -----------------------
# Helper functions
# -----------------------
def log(s=""):
    print(s)

def run_and_stream(cmd, cwd=None, env=None):
    """Run a command list and stream its output. Returns returncode."""
    if isinstance(cmd, str):
        # try to avoid shell by splitting when possible
        cmd_list = cmd if os.name == 'nt' else cmd.split()
    else:
        cmd_list = cmd
    log(f"> {' '.join(cmd_list)} (cwd={cwd})")
    try:
        p = subprocess.Popen(cmd_list, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, shell=False)
    except FileNotFoundError as e:
        log(f"Command not found: {cmd_list[0]}. Error: {e}")
        return 127
    except Exception as e:
        log(f"Failed to start process: {e}")
        return 1

    try:
        for line in p.stdout:
            print(line, end="")
    except Exception:
        pass
    p.wait()
    return p.returncode

def handle_remove_readonly(func, path, exc_info):
    """onerror handler for shutil.rmtree on Windows"""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception as e:
        # last resort: try to remove file via command
        try:
            if os.name == 'nt':
                subprocess.run(["attrib", "-r", path], check=False, shell=True)
                func(path)
            else:
                func(path)
        except Exception:
            pass

def safe_remove_dir(path):
    if not os.path.exists(path):
        return
    log(f"🧹 Removing existing directory: {path}")
    shutil.rmtree(path, onerror=handle_remove_readonly)
    # tiny delay to let FS release locks
    time.sleep(0.2)

def which(exe):
    from shutil import which as _which
    return _which(exe)

# -----------------------
# GitHub helper
# -----------------------
GITHUB_API = "https://api.github.com/search/repositories"

def find_repo_by_query(query: str) -> Optional[dict]:
    """Query GitHub API for repositories matching query. Returns top item or None.
       Use GITHUB_TOKEN env var if present."""
    token = os.environ.get("GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"
    params = {"q": query, "sort": "stars", "order": "desc", "per_page": 1}
    try:
        resp = requests.get(GITHUB_API, headers=headers, params=params, timeout=15)
    except Exception as e:
        log(f"❌ GitHub API request failed: {e}")
        return None
    if resp.status_code != 200:
        log(f"❌ GitHub API error: {resp.status_code} {resp.text[:200]}")
        return None
    data = resp.json()
    items = data.get("items") or []
    if not items:
        return None
    return items[0]

# -----------------------
# Project detection & run
# -----------------------
def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def detect_project_type(path: str) -> str:
    p = Path(path)
    names = {x.name.lower() for x in p.iterdir() if x.is_file()}
    # quick checks
    if "package.json" in names:
        return "node"
    if "requirements.txt" in names or "pyproject.toml" in names or "setup.py" in names or any(x.suffix == ".py" for x in p.iterdir()):
        # more specific python frameworks
        # check for Django manage.py
        if (p / "manage.py").exists():
            return "django"
        # check python files for fastapi/flask
        for py in p.rglob("*.py"):
            try:
                txt = py.read_text(encoding="utf-8", errors="ignore")
                if "FastAPI(" in txt or "from fastapi" in txt:
                    return "fastapi"
                if "Flask(" in txt or "from flask" in txt:
                    return "flask"
            except Exception:
                continue
        return "python"
    if "pom.xml" in names:
        return "java-maven"
    if "build.gradle" in names or "build.gradle.kts" in names:
        return "java-gradle"
    # c/c++
    if any(p.glob("*.cpp")) or any(p.glob("*.c")):
        # prefer Makefile or CMakeLists
        if (p / "Makefile").exists() or (p / "CMakeLists.txt").exists():
            return "cpp"
        return "cpp"
    # static web
    if (p / "index.html").exists():
        return "static-html"
    return "unknown"

def run_python_project(path: str):
    log("📦 Detected Python project")
    # install requirements if present
    req = Path(path) / "requirements.txt"
    if req.exists():
        if which("python") is None and which("py") is None:
            log("❌ Python not found in PATH.")
            return
        py_exec = sys.executable or "python"
        rc = run_and_stream([py_exec, "-m", "pip", "install", "-r", str(req)], cwd=path)
        if rc != 0:
            log("⚠ pip install returned non-zero code.")
    # try Django
    if (Path(path) / "manage.py").exists():
        log("▶️ Running Django dev server (python manage.py runserver 0.0.0.0:8000)")
        py_exec = sys.executable or "python"
        run_and_stream([py_exec, "manage.py", "runserver", "0.0.0.0:8000"], cwd=path)
        return
    # check for fastapi files
    for py in Path(path).rglob("*.py"):
        try:
            txt = py.read_text(encoding="utf-8", errors="ignore")
            if "FastAPI(" in txt or "from fastapi" in txt:
                # ensure uvicorn installed
                py_exec = sys.executable or "python"
                run_and_stream([py_exec, "-m", "pip", "install", "uvicorn[standard]"], cwd=path)
                module = py.stem
                # attempt to run uvicorn module:app
                log(f"▶️ Running FastAPI via uvicorn {module}:app --reload")
                run_and_stream([py_exec, "-m", "uvicorn", f"{module}:app", "--reload", "--host", "0.0.0.0", "--port", "8000"], cwd=path)
                return
        except Exception:
            continue
    # check for flask
    for py in Path(path).rglob("*.py"):
        try:
            txt = py.read_text(encoding="utf-8", errors="ignore")
            if "Flask(" in txt or "from flask" in txt:
                py_exec = sys.executable or "python"
                # try to run py directly (many flask apps run with python app.py)
                log(f"▶️ Running Flask app via python {py.name}")
                run_and_stream([py_exec, py.name], cwd=str(py.parent))
                return
        except Exception:
            continue
    # fallback: run a main-like file if exists
    for candidate in ["app.py", "main.py", "run.py"]:
        if (Path(path) / candidate).exists():
            py_exec = sys.executable or "python"
            log(f"▶️ Running {candidate}")
            run_and_stream([py_exec, candidate], cwd=path)
            return
    # if only one .py file exists, run it
    py_files = list(Path(path).glob("*.py"))
    if len(py_files) == 1:
        py_exec = sys.executable or "python"
        log(f"▶️ Running single python file {py_files[0].name}")
        run_and_stream([py_exec, py_files[0].name], cwd=path)
        return
    log("⚠ No clear Python entrypoint found. You may need to run a file manually.")

def run_node_project(path: str):
    log("📦 Detected Node.js project")
    if which("npm") is None:
        log("❌ npm not found in PATH.")
        return
    # npm install
    rc = run_and_stream(["npm", "install"], cwd=path)
    if rc != 0:
        log("⚠ npm install returned non-zero code.")
    # read package.json to decide start command
    pkg = load_json(os.path.join(path, "package.json"))
    scripts = (pkg.get("scripts") if pkg else {}) or {}
    # prefer common dev/start scripts
    if "dev" in scripts:
        run_and_stream(["npm", "run", "dev"], cwd=path)
        return
    if "start" in scripts:
        run_and_stream(["npm", "start"], cwd=path)
        return
    # try node index.js or server.js
    for candidate in ["index.js", "server.js", "app.js"]:
        if (Path(path) / candidate).exists():
            run_and_stream(["node", candidate], cwd=path)
            return
    log("⚠ No npm 'start'/'dev' script or predictable entry; check package.json manually.")

def run_java_maven(path: str):
    log("📦 Detected Java (Maven) project")
    if which("mvn") is None:
        log("❌ mvn not found in PATH.")
        return
    run_and_stream(["mvn", "clean", "install"], cwd=path)
    # try spring-boot run
    run_and_stream(["mvn", "spring-boot:run"], cwd=path)

def run_java_gradle(path: str):
    log("📦 Detected Java (Gradle) project")
    if which("gradle") is None:
        log("❌ gradle not found in PATH.")
        return
    run_and_stream(["gradle", "build"], cwd=path)
    run_and_stream(["gradle", "bootRun"], cwd=path)

def run_cpp_project(path: str):
    log("📦 Detected C/C++ project")
    # prefer Makefile
    if (Path(path) / "Makefile").exists():
        if which("make") is None:
            log("❌ make not found in PATH.")
            return
        run_and_stream(["make"], cwd=path)
        exe = Path(path) / "a.out"
        if exe.exists():
            run_and_stream([str(exe)], cwd=path)
            return
    # try compile all cpp files
    cpp_files = [str(p) for p in Path(path).glob("*.cpp")]
    if cpp_files:
        if which("g++") is None:
            log("❌ g++ not found in PATH.")
            return
        outname = "program.exe" if os.name == "nt" else "program"
        rc = run_and_stream(["g++", "-o", outname] + cpp_files, cwd=path)
        if rc == 0:
            run_and_stream([os.path.join(".", outname)], cwd=path)
            return
    # try .c files with gcc
    c_files = [str(p) for p in Path(path).glob("*.c")]
    if c_files:
        if which("gcc") is None:
            log("❌ gcc not found in PATH.")
            return
        outname = "program.exe" if os.name == "nt" else "program"
        rc = run_and_stream(["gcc", "-o", outname] + c_files, cwd=path)
        if rc == 0:
            run_and_stream([os.path.join(".", outname)], cwd=path)
            return
    log("⚠ No build/run strategy found for C/C++ project.")

def run_static_html(path: str):
    log("📦 Static HTML detected (index.html). Opening in default browser.")
    import webbrowser
    webbrowser.open("file://" + str(Path(path).resolve() / "index.html"))

def attempt_run(repo_path: str, project_type: str):
    try:
        if project_type == "python":
            run_python_project(repo_path)
        elif project_type == "flask":
            run_python_project(repo_path)
        elif project_type == "fastapi":
            run_python_project(repo_path)
        elif project_type == "django":
            run_python_project(repo_path)
        elif project_type == "node":
            run_node_project(repo_path)
        elif project_type == "java-maven":
            run_java_maven(repo_path)
        elif project_type == "java-gradle":
            run_java_gradle(repo_path)
        elif project_type == "cpp":
            run_cpp_project(repo_path)
        elif project_type == "static-html":
            run_static_html(repo_path)
        else:
            log("⚠ Unknown project type. Trying fallback heuristics...")
            # fallback heuristics
            # try to run single .py
            p = Path(repo_path)
            py_files = [x.name for x in p.glob("*.py")]
            if len(py_files) == 1:
                run_and_stream([sys.executable, py_files[0]], cwd=repo_path)
                return
            js_files = [x.name for x in p.glob("*.js")]
            if len(js_files) == 1 and which("node"):
                run_and_stream(["node", js_files[0]], cwd=repo_path)
                return
            log("❌ Could not automatically run this repository. Inspect README / repo files.")
    except Exception as e:
        log(f"❌ Error while trying to run project: {e}")

# -----------------------
# Main
# -----------------------
def main():
    if which("git") is None:
        log("❌ 'git' is required but not found in PATH. Install git and try again.")
        sys.exit(1)

    user_input = input("Enter repo (user/repo) or search query: ").strip()
    if "/" in user_input and len(user_input.split("/")) == 2:
        # treat as direct repo
        repo_full = user_input
        clone_url = f"https://github.com/{repo_full}.git"
    else:
        # search query
        log(f"🔍 Searching GitHub for top repo matching: {user_input}")
        item = find_repo_by_query(user_input)
        if not item:
            log("❌ No repository found for that query.")
            sys.exit(1)
        repo_full = item.get("full_name")
        clone_url = item.get("clone_url")
        log(f"✅ Selected: {repo_full} (clone_url={clone_url})")

    repo_dir = repo_full.split("/")[-1]

    # remove old dir if present
    if os.path.exists(repo_dir):
        safe_remove_dir(repo_dir)

    # clone
    log(f"⬇️ Cloning {clone_url} ...")
    rc = run_and_stream(["git", "clone", clone_url, repo_dir])
    if rc != 0:
        log("❌ git clone failed.")
        sys.exit(1)

    # detect
    project_type = detect_project_type(repo_dir)
    log(f"🔎 Detected project type: {project_type}")

    # install & run
    attempt_run(repo_dir, project_type)
    log("✅ Done (script finished). If the project started a server, it may still be running in this process.")

if __name__ == "__main__":
    main()
