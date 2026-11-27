"""Install private local studio for the current Windows user; no admin privileges required."""
import getpass, os, shutil, subprocess, sys, time, webbrowser
from pathlib import Path
import httpx
from keyring.backends.Windows import WinVaultKeyring

if os.name!="nt":raise SystemExit("Windows only")
source=Path(__file__).resolve().parent.parent
state=Path(os.environ["LOCALAPPDATA"])/"PortfolioLab"
destination=state/"app"
vault=WinVaultKeyring()
startup=Path(os.environ["APPDATA"])/"Microsoft"/"Windows"/"Start Menu"/"Programs"/"Startup"
print("Portfolio Lab - one-time setup")
print("Secrets are stored in Windows Credential Manager for your Windows account.")
password=vault.get_password("PortfolioLab","admin")
if not password:
    while True:
        password=getpass.getpass("Create admin password (10+ characters): ")
        if len(password)<10:
            print("Password must be at least 10 characters.")
            continue
        if password==getpass.getpass("Repeat password: "):break
        print("Passwords do not match. Try again.")
token=vault.get_password("PortfolioLab","github")
if not token or input("Replace saved GitHub token? [y/N]: ").strip().lower()=="y":
    token=getpass.getpass("GitHub fine-grained token (hidden): ").strip()
if not token:raise SystemExit("GitHub token required.")
try:
    response=httpx.get("https://api.github.com/repos/sangmin030310/portfolio_lab/contents/data.js",headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json"},timeout=20)
    if response.status_code!=200:raise SystemExit("GitHub connection failed: HTTP "+str(response.status_code)+". Check token access.")
except httpx.HTTPError:raise SystemExit("GitHub connection failed. Check internet connection.")
vault.set_password("PortfolioLab","admin",password)
vault.set_password("PortfolioLab","github",token)
destination.mkdir(parents=True,exist_ok=True)
for name in ("style.css","common.js"):
    if (source/name).resolve()!=(destination/name).resolve():shutil.copy2(source/name,destination/name)
if (source/"admin").resolve()!=(destination/"admin").resolve():
    shutil.copytree(source/"admin",destination/"admin",dirs_exist_ok=True,ignore=shutil.ignore_patterns("__pycache__","*.pyc","*.json",".env","*.db"))
startup.mkdir(parents=True,exist_ok=True)
# ASCII environment variable paths keep the script compatible with Korean Windows usernames.
launcher=('@echo off\r\nstart "Portfolio Lab local server" /min "%LOCALAPPDATA%\\PortfolioLab\\venv\\Scripts\\python.exe" "%LOCALAPPDATA%\\PortfolioLab\\app\\admin\\server.py" --background\r\n')
(startup/"PortfolioLab.cmd").write_bytes(launcher.encode("ascii"))
print("Installed. Windows sign-in will start the local server.")
try:
    check=httpx.get("http://127.0.0.1:8765/",timeout=2)
    if check.status_code==200 and "Portfolio Lab" in check.text:
        print("An existing studio is running. Close its server window and use start_admin.bat to load the new version, or restart Windows.")
    else: print("Port 8765 is occupied. Close the conflicting program before starting.")
except httpx.HTTPError:
    subprocess.Popen([sys.executable,str(destination/"admin"/"server.py"),"--background"],creationflags=subprocess.CREATE_NEW_CONSOLE)
    time.sleep(2)
webbrowser.open("http://127.0.0.1:8765/")
print("Setup finished. Sign in and connect ChatGPT in the studio. Actual GitHub write and AI calls still require testing.")
