"""Configure the pilot manager account interactively; no plaintext password is stored."""
import argparse
import getpass
import json
from pathlib import Path
from fitness.tenancy import TenantRegistry
from fitness.manager_sessions import ManagerSessions
from fitness.meta_webhook import private_file

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--username",required=True)
    args=p.parse_args()
    root=Path("/opt/lukmi-ai/data/commercial")
    r=TenantRegistry(root)
    key=json.loads(private_file(root/"fitness-pilot.json"))["admin_token"]
    password=getpass.getpass("Nueva contraseña (no visible): ")
    if password!=getpass.getpass("Repite contraseña: "):raise SystemExit("Las contraseñas no coinciden")
    ManagerSessions(r).configure_password(key,args.username,password)
    print("Acceso por usuario y contraseña configurado.")
if __name__=="__main__":main()
