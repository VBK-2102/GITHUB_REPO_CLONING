import os
import subprocess
import requests
import shutil
import stat
import sys

# ========== CONFIG ==========
GITHUB_TOKEN = ""   # ⚠️ Replace with your GitHub token
SEARCH_KEYWORD = input("Enter the GitHub search keyword or repo name: ")  # keyword or repo name
MAX_REPOS_TO_TRY = 5
CLONE_DIR = "cloned_repo"
# ============================


def handle_remove_readonly(func, path, exc):
    """Fix Windows permission errors when deleting .git files."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def safe_rmtree(path):
    if os.path.exists(path):
        shutil.rmtree(path, onerror=handle_remove_readonly)


def search_repos(keyword, max_results=5):
    url = f"https://api.github.com/search/repositories?q={keyword}&sort=stars&order=desc&per_page={max_results}"
    headers = {"Authorization": f"token {GITHUB_TOKEN}"}
    r = requests.get(url, headers=headers)
    r.raise_for_status()
    return [item["clone_url"] for item in r.json().get("items", [])]


def install_requirements():
    if os.path.exists("requirements.txt"):
        print("📦 Installing Python dependencies ...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], check=False)


def find_runnable_files():
    runnable = []
    for root, _, files in os.walk("."):
        for file in files:
            if file.lower() in ["app.py", "main.py", "server.py", "manage.py", "run.py","calendar.py"]:
                runnable.append(os.path.join(root, file))
    return runnable

def find_file_recursive(filename):
    for root, _, files in os.walk("."):
        if filename in files:
            return os.path.join(root, filename)
    return None


def detect_project_type():

    if find_file_recursive("requirements.txt") or any(find_runnable_files()):
        return "python"
    elif find_file_recursive("package.json"):
        return "node"
    elif find_file_recursive("index.html"):
        return "html"
    # Fallback: check for any .py file (prefer repo name)
    py_files = []
    repo_name = os.path.basename(os.getcwd())
    for root, _, files in os.walk("."):
        for file in files:
            if file.endswith(".py"):
                py_files.append(os.path.join(root, file))
    if py_files:
        # Prefer file matching repo name
        for f in py_files:
            if repo_name.lower() in os.path.basename(f).lower():
                return ("single_py", f)
        return ("single_py", py_files[0])
    return None


def run_project(project_type):
    # ...existing run_project code from previous patch...
    if isinstance(project_type, tuple) and project_type[0] == "single_py":
        file = project_type[1]
        print(f"\n🚀 Running Python script {file} ...\n")
        subprocess.run([sys.executable, file])
        return True

    if project_type == "python":
        import webbrowser
        import re
        py_dir = os.path.dirname(find_file_recursive("requirements.txt") or find_runnable_files()[0])
        if py_dir and py_dir != ".":
            os.chdir(py_dir)
        install_requirements()
        runnable_files = find_runnable_files()
        if not runnable_files:
            print("⚠️ No Python runnable file found.")
            return False
        file = runnable_files[0]
        print(f"\n🚀 Running Python file {file} ...\n")

        def run_and_open():
            proc = subprocess.Popen([sys.executable, file], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            url_opened = False
            for line in proc.stdout:
                print(line, end='')
                if not url_opened:
                    match = re.search(r'(http://127\.0\.0\.1:\d+)', line)
                    if match:
                        webbrowser.open_new_tab(match.group(1))
                        url_opened = True
            proc.stdout.close()
            proc.wait()

        run_and_open()
        return True

    elif project_type == "node":
        import shutil
        node_dir = os.path.dirname(find_file_recursive("package.json") or ".")
        if node_dir and node_dir != ".":
            os.chdir(node_dir)
        if not os.path.exists("package.json"):
            print("❌ package.json not found. This is not a valid Node.js project directory.")
            return False
        npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
        if shutil.which(npm_cmd) is None:
            print(f"❌ {npm_cmd} is not installed or not found in PATH. Please install Node.js and npm.")
            return False
        print("📦 Installing Node.js dependencies ...")
        try:
            result_install = subprocess.run([npm_cmd, "install"], check=True)
        except FileNotFoundError:
            print(f"❌ {npm_cmd} command not found. Make sure Node.js and npm are installed and in your PATH.")
            return False
        except subprocess.CalledProcessError:
            print("❌ npm install failed. Make sure npm is installed and package.json is valid.")
            return False

        # Try to build before starting (for Next.js and similar frameworks)
        print("\n🔨 Building Node.js project ...\n")
        try:
            result_build = subprocess.run([npm_cmd, "run", "build"], check=True)
        except FileNotFoundError:
            print(f"❌ {npm_cmd} command not found. Make sure Node.js and npm are installed and in your PATH.")
            return False
        except subprocess.CalledProcessError:
            print("❌ npm run build failed. Check your build scripts.")
            return False

        print("\n🚀 Running Node.js project ...\n")
        import webbrowser
        import re
        try:
            proc = subprocess.Popen([npm_cmd, "start"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            url_opened = False
            for line in proc.stdout:
                print(line, end='')
                if not url_opened:
                    match = re.search(r'(http://localhost:\d+)', line)
                    if match:
                        webbrowser.open_new_tab(match.group(1))
                        url_opened = True
            proc.stdout.close()
            proc.wait()
        except FileNotFoundError:
            print(f"❌ {npm_cmd} command not found. Make sure Node.js and npm are installed and in your PATH.")
            return False
        except subprocess.CalledProcessError:
            print("❌ npm start failed. Check your package.json scripts.")
            return False
        return True

    elif project_type == "html":
        import webbrowser
        import time
        html_dir = os.path.dirname(find_file_recursive("index.html") or ".")
        if html_dir and html_dir != ".":
            os.chdir(html_dir)
        print("🌐 Serving static HTML with Python http.server ...")
        port = 8000

        def open_browser():
            time.sleep(1)
            webbrowser.open_new_tab(f"http://localhost:{port}")

        import threading
        threading.Thread(target=open_browser, daemon=True).start()
        subprocess.run([sys.executable, "-m", "http.server", str(port)])
        return True

    else:
        print("❌ Unknown project type")
        return False


    if project_type == "python":
        import webbrowser
        import re
        py_dir = os.path.dirname(find_file_recursive("requirements.txt") or find_runnable_files()[0])
        if py_dir and py_dir != ".":
            os.chdir(py_dir)
        install_requirements()
        runnable_files = find_runnable_files()
        if not runnable_files:
            print("⚠️ No Python runnable file found.")
            return False
        file = runnable_files[0]
        print(f"\n🚀 Running Python file {file} ...\n")

        def run_and_open():
            proc = subprocess.Popen([sys.executable, file], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            url_opened = False
            for line in proc.stdout:
                print(line, end='')
                if not url_opened:
                    match = re.search(r'(http://127\.0\.0\.1:\d+)', line)
                    if match:
                        webbrowser.open_new_tab(match.group(1))
                        url_opened = True
            proc.stdout.close()
            proc.wait()

        run_and_open()
        return True

    elif project_type == "node":
        import shutil
        node_dir = os.path.dirname(find_file_recursive("package.json") or ".")
        if node_dir and node_dir != ".":
            os.chdir(node_dir)
        if not os.path.exists("package.json"):
            print("❌ package.json not found. This is not a valid Node.js project directory.")
            return False
        if shutil.which("npm") is None:
            print("❌ npm is not installed or not found in PATH. Please install Node.js and npm.")
            return False
        print("📦 Installing Node.js dependencies ...")
        try:
            result_install = subprocess.run(["npm", "install"], check=True)
        except FileNotFoundError:
            print("❌ npm command not found. Make sure Node.js and npm are installed and in your PATH.")
            return False
        except subprocess.CalledProcessError:
            print("❌ npm install failed. Make sure npm is installed and package.json is valid.")
            return False
        print("\n🚀 Running Node.js project ...\n")
        try:
            result_start = subprocess.run(["npm", "start"], check=True)
        except FileNotFoundError:
            print("❌ npm command not found. Make sure Node.js and npm are installed and in your PATH.")
            return False
        except subprocess.CalledProcessError:
            print("❌ npm start failed. Check your package.json scripts.")
            return False
        return True

    elif project_type == "html":
        import webbrowser
        import time
        html_dir = os.path.dirname(find_file_recursive("index.html") or ".")
        if html_dir and html_dir != ".":
            os.chdir(html_dir)
        print("🌐 Serving static HTML with Python http.server ...")
        port = 8000

        def open_browser():
            time.sleep(1)
            webbrowser.open_new_tab(f"http://localhost:{port}")

        import threading
        threading.Thread(target=open_browser, daemon=True).start()
        subprocess.run([sys.executable, "-m", "http.server", str(port)])
        return True

    else:
        print("❌ Unknown project type")
        return False


def clone_and_run(repo_url):
    safe_rmtree(CLONE_DIR)

    print(f"\n📥 Cloning {repo_url} ...")
    subprocess.run(["git", "clone", repo_url, CLONE_DIR], check=True)

    os.chdir(CLONE_DIR)

    project_type = detect_project_type()
    if not project_type:
        print("⚠️ Could not detect project type.")
        os.chdir("..")
        return False

    success = run_project(project_type)

    os.chdir("..")
    return success


def main():
    repos = search_repos(SEARCH_KEYWORD, MAX_REPOS_TO_TRY)
    if not repos:
        print("❌ No repos found.")
        return

    for repo in repos:
        try:
            if clone_and_run(repo):
                print(f"\n✅ Successfully ran {repo}")
                return
        except Exception as e:
            print(f"❌ Error with {repo}: {e}")
            os.chdir("..")

    print("\n❌ None of the repos could be run successfully.")


if __name__ == "__main__":
    main()
