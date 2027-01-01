import multiprocessing
import subprocess
import requests
import os
import sys
from pathlib import Path

# Ensure the running interpreter's site-packages is on sys.path early so spawned children can import packages
try:
    import sysconfig, site as _site  # type: ignore
    site_packages = sysconfig.get_paths().get('purelib') or (_site.getsitepackages()[0] if _site.getsitepackages() else None)
    if site_packages and site_packages not in sys.path:
        sys.path.insert(0, site_packages)
except Exception:
    # best-effort only; continue even if we can't compute site-packages
    pass

def _load_env_file(path: Path):
    if not path.is_file():
        return
    with path.open('r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if '=' not in line:
                continue
            key, val = line.split('=', 1)
            key = key.strip()
            val = val.strip().strip('\'"')
            if key and val and key not in os.environ:
                os.environ[key] = val

def ensure_env_loaded():
    # try python-dotenv first
    try:
        from dotenv import load_dotenv  # type: ignore
        # load .env from project root (this file's parent)
        load_dotenv(dotenv_path=Path(__file__).parent / '.env')
        return
    except Exception:
        # fallback: parse .env manually
        _load_env_file(Path(__file__).parent / '.env')

# Ensure environment variables are loaded before creating child processes
ensure_env_loaded()

from engine import providers


def start_local_router():
    """Only start a missing default local gateway. Never spawn over an HTTP error."""
    for role in providers.ROLES:
        try:
            profile = providers.active(role).validate()
        except providers.ConfigurationError:
            continue
        if (profile.provider != "omniroute" or profile.base_url not in
                ("http://localhost:20128/v1", "http://127.0.0.1:20128/v1")):
            continue
        try:
            requests.get(profile.base_url + "/models", headers=profile.headers(),
                         allow_redirects=False, timeout=2)
        except requests.ConnectionError:
            try:
                subprocess.Popen(["cmd.exe", "/d", "/c", "omniroute"],
                                 creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            except OSError:
                print("OmniRoute unavailable. Open Settings → AI connections after sign-in.")
        except requests.RequestException:
            print("Local gateway did not respond. Check AI connections after sign-in.")
        return


# To run Jarvis
def startJarvis(*events):
    from main import start
    start(*events)


def listenHotword(*events):
    from engine.wake_word import listen
    listen(*events)


def diagnostics(args):
    from engine import connections, vision

    profile = providers.active("vision")
    name = providers.NAMES[profile.provider]
    if args.list_models:
        try:
            models = providers.catalog(profile)
        except providers.ConfigurationError as exc:
            sys.exit(f"{name}: {exc}")
        for model, image in models.items():
            print(model + (" [image input]" if image else ""))
        return 0
    source = "saved profile" if profile.saved else "environment"
    print(f"Vision provider: {name} ({source})")
    print("Testing generated digits only. No desktop or camera capture.")
    if args.find_vision:
        model = connections.find_vision(profile, print)
        if model:
            print(f"VISION OK - Choose this exact ID under Settings → AI connections → Vision: {model}")
            if not profile.saved:
                print(f"{profile.provider.upper()}_VISION_MODEL={model}")
            return 0
        print("No verified free image route found. No settings were changed.")
        return 1
    if providers.valid_id(profile.model) and not (profile.key and profile.key in profile.model):
        print("Vision model:", profile.model)
    ok, message = vision.check_vision_route(profile)
    print(("VISION OK - " if ok else "VISION FAILED - ") + message)
    return 0 if ok else 1


def main():
    import argparse
    from engine.desktop_runtime import desktop_session, supervise

    parser = argparse.ArgumentParser(description="JARVIS desktop")
    commands = parser.add_mutually_exclusive_group()
    commands.add_argument("--list-models", action="store_true", help="List the vision provider's exact IDs")
    commands.add_argument("--test-vision", action="store_true", help="Send one generated test card")
    commands.add_argument("--find-vision", action="store_true",
                          help="Try up to four listed :free image models with synthetic cards only")
    commands.add_argument("--safe-mode", action="store_true", help="Skip automatic listening and ADB")
    args = parser.parse_args()
    if args.list_models or args.test_vision or args.find_vision:
        try:
            # Windows redirected output may otherwise fail on arrows or model names.
            if hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            return diagnostics(args)
        except providers.ConfigurationError as exc:
            sys.exit(str(exc))

    os.chdir(Path(__file__).resolve().parent)
    with desktop_session("data", args.safe_mode) as (safe, log):
        os.environ["JARVIS_RECOVERY_MODE"] = "1" if safe else "0"
        if not safe:
            start_local_router()
        supervise(multiprocessing, startJarvis, listenHotword, safe, log)
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
