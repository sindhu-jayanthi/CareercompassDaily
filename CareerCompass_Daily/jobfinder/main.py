import argparse
import asyncio
from jobfinder.config import load_regions
from jobfinder.logging_config import configure_logging
from jobfinder.pipeline import run_india_dry_run, run_region_live

def main():
    regions = load_regions()
    parser = argparse.ArgumentParser(description="CareerCompass AI remote job digest")
    parser.add_argument("--region", choices=list(regions), default="india")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Offline India fixture preview.")
    mode.add_argument("--live-sources", action="store_true", help="Fetch jobs and preview; do not email.")
    mode.add_argument("--send", action="store_true", help="Fetch jobs and send the email digest.")
    args = parser.parse_args()
    configure_logging()
    if args.dry_run:
        if args.region != "india":
            parser.error("--dry-run is available only for India.")
        subject, html, stats = run_india_dry_run()
    else:
        subject, html, stats = asyncio.run(run_region_live(args.region, send=args.send))
    print("\\n" + "=" * 72)
    print("EMAIL SENT" if args.send else "PREVIEW ONLY — NOT SENT")
    print("Subject:", subject)
    print("=" * 72)
    print(html)
    print("Run statistics:", stats)

if __name__ == "__main__":
    main()
