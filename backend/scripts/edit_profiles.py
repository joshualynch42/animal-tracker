"""List species profiles that still need facts added by hand (project plan task 29).

Facts are edited directly in backend/state/species_profiles.json; this lists what is missing.
"""

from animal_tracker.movebank_feed.config import FEED_DATA_DIR, STATE_DIR
from animal_tracker.movebank_feed.store import FeedStore

FACT_FIELDS = ("display_name", "diet", "native_range", "fun_fact")


def main() -> None:
    flagged = FeedStore(FEED_DATA_DIR, STATE_DIR).flagged_profiles()
    if not flagged:
        print("No species profiles need review.")
        return
    for slug, profile in flagged:
        missing = [field for field in FACT_FIELDS if getattr(profile, field) is None]
        print(f"{slug}: missing {', '.join(missing)}")


if __name__ == "__main__":
    main()
