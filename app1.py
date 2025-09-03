import os
import subprocess
from github import Github, Auth

# ✅ Use GitHub token
GITHUB_TOKEN = ""
auth = Auth.Token(GITHUB_TOKEN)
g = Github(auth=auth)

def install_requirements(repo_name):
    req_path = os.path.join(repo_name, "requirements.txt")
    if os.path.exists(req_path):
        print("📦 Installing dependencies...")
        subprocess.run(["pip", "install", "-r", req_path])

def find_entry_point(repo_name):
    candidates = ["main.py", "app.py", "run.py"]
    found = []

    for root, dirs, files in os.walk(repo_name):
        for file in files:
            if file in candidates or file.endswith(".py"):
                found.append(os.path.join(root, file))

    if not found:
        return None

    # Prioritize known names
    for name in candidates:
        for f in found:
            if f.endswith(name):
                return f

    # If no standard file, pick the first .py file
    return found[0]

def clone_and_run(repo_url, repo_name):
    print(f"\n📥 Cloning: {repo_url}")
    if os.path.exists(repo_name):
        print(f"⚠️ Repo {repo_name} already exists, deleting...")
        subprocess.run(["rm", "-rf", repo_name], shell=True)

    subprocess.run(["git", "clone", repo_url, repo_name])

    print(f"\n🔎 Analyzing files in {repo_name}...")
    for root, dirs, files in os.walk(repo_name):
        for file in files:
            if file.endswith(".py"):
                path = os.path.join(root, file)
                print(f"📄 Found Python file: {path}")

    install_requirements(repo_name)

    print(f"\n▶️ Trying to run project {repo_name}...")
    entry = find_entry_point(repo_name)
    if entry:
        print(f"🚀 Running: {entry}")
        subprocess.run(["python", entry])
    else:
        print("⚠️ No runnable Python file found.")

def main():
    keyword = input("🔎 Enter GitHub repo keyword: ")
    print(f"\nSearching GitHub for repos matching '{keyword}'...")

    repos = g.search_repositories(query=keyword, sort="stars", order="desc")

    for repo in repos[:1]:  # take top 1 result
        print(f"✅ Found repo: {repo.full_name} ({repo.stargazers_count}⭐)")
        print(f"📌 Description: {repo.description}")
        print(f"🔗 URL: {repo.clone_url}")
        clone_and_run(repo.clone_url, repo.name)

if __name__ == "__main__":
    main()
