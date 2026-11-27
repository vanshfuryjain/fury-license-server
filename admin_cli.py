import argparse
import requests
import json
import os
import sys

DEFAULT_SERVER = os.environ.get("LICENSE_SERVER_URL", "https://fury-license-server.onrender.com")
DEFAULT_SECRET = os.environ.get("ADMIN_SECRET", "EnzoSuperSecretAdminKey2026")

def get_headers(secret):
    return {
        "X-Admin-Secret": secret,
        "Content-Type": "application/json"
    }

def create_key(server, secret, days, note, prefix):
    url = f"{server.rstrip('/')}/api/admin/create"
    payload = {
        "duration_days": days,
        "note": note,
        "prefix": prefix
    }
    try:
        res = requests.post(url, json=payload, headers=get_headers(secret), timeout=10)
        if res.status_code == 201:
            data = res.json()
            print("=" * 50)
            print("🎉 NEW LICENSE KEY GENERATED")
            print("=" * 50)
            print(f"Key:           {data['license_key']}")
            print(f"Duration:      {data['duration_days']} Days")
            print(f"Note/Customer: {data['note']}")
            print("=" * 50)
            print("👉 Send this key to your customer!")
        else:
            print(f"❌ Error ({res.status_code}): {res.text}")
    except Exception as e:
        print(f"❌ Failed to connect to server: {e}")

def list_keys(server, secret):
    url = f"{server.rstrip('/')}/api/admin/list"
    try:
        res = requests.get(url, headers=get_headers(secret), timeout=10)
        if res.status_code == 200:
            data = res.json()
            keys = data.get("keys", [])
            print("=" * 75)
            print(f"📋 ALL LICENSES (Total: {data.get('total', 0)})")
            print("=" * 75)
            print(f"{'Key':<22} | {'Days':<5} | {'Status':<11} | {'HWID':<15} | {'Note'}")
            print("-" * 75)
            for k in keys:
                hwid_disp = (k['hwid'][:12] + "...") if k['hwid'] else "None"
                print(f"{k['license_key']:<22} | {k['duration_days']:<5} | {k['status']:<11} | {hwid_disp:<15} | {k['note'] or ''}")
            print("=" * 75)
        else:
            print(f"❌ Error ({res.status_code}): {res.text}")
    except Exception as e:
        print(f"❌ Failed to connect to server: {e}")

def reset_hwid(server, secret, key):
    url = f"{server.rstrip('/')}/api/admin/reset_hwid"
    try:
        res = requests.post(url, json={"license_key": key}, headers=get_headers(secret), timeout=10)
        if res.status_code == 200:
            print(f"✅ Success: HWID for '{key}' has been reset! Customer can now activate on a new PC.")
        else:
            print(f"❌ Error ({res.status_code}): {res.text}")
    except Exception as e:
        print(f"❌ Failed to connect to server: {e}")

def main():
    parser = argparse.ArgumentParser(description="Fury License Manager CLI")
    parser.add_argument("--server", default=DEFAULT_SERVER, help="License server URL")
    parser.add_argument("--secret", default=DEFAULT_SECRET, help="Admin secret password")

    subparsers = parser.add_subparsers(dest="command")

    # create
    create_p = subparsers.add_parser("create", help="Create a new license key")
    create_p.add_argument("--days", type=int, default=30, help="Duration in days (e.g. 7, 30, 365)")
    create_p.add_argument("--note", default="Customer", help="Customer name or note")
    create_p.add_argument("--prefix", default="ENZO", help="Key prefix")

    # list
    subparsers.add_parser("list", help="List all generated licenses")

    # reset
    reset_p = subparsers.add_parser("reset", help="Reset HWID for a key (allows transferring PC)")
    reset_p.add_argument("key", help="The license key to reset")

    args = parser.parse_args()

    if args.command == "create":
        create_key(args.server, args.secret, args.days, args.note, args.prefix)
    elif args.command == "list":
        list_keys(args.server, args.secret)
    elif args.command == "reset":
        reset_hwid(args.server, args.secret, args.key)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
