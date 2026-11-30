"""Small replaceable scheduler shared by term and code questions."""
# Use datetime, timedelta, timezone from datetime.
from datetime import datetime, timedelta, timezone
# Load logging.
import logging
# Load random.
import random

# Days to wait after a review, indexed by mastery level. Level zero is due immediately.
INTERVALS = (0, 1, 3, 7, 14, 30, 60)


def review_time(mastery, now):
    """Return the next review date by adding the mastery interval to now. Scores beyond the table use its nearest end."""
    # Return now + timedelta(days=INTERVALS[min(max(mastery, 0), 6)]).
    return now + timedelta(days=INTERVALS[min(max(mastery, 0), 6)])


def record_answer(record: dict, correct: bool, now=None, **details):
    """Update one source record in place after grading. correct selects the counter and details accompany the history entry. An optional now fixes the review clock. The caller saves the record."""
    # Set now from now or datetime.now(timezone.utc).
    now = now or datetime.now(timezone.utc)
    # Use record.get('mastery', 0) to obtain before.
    before = record.get("mastery", 0)
    # Use details.get('attempts') to obtain attempts.
    attempts = details.get('attempts')
    # Take this branch when attempts is None.
    if attempts is None:
        # Set gain to 1.
        gain = 1  # CLI answers predate interactive retry counts.
    # Take this branch when attempts == 1.
    elif attempts == 1:
        # Set gain to 2.
        gain = 2
    # Take this branch when attempts == 2.
    elif attempts == 2:
        # Set gain to 1.
        gain = 1
    else:  # Use the alternative path when the preceding condition does not apply.
        # Set gain to 0.
        gain = 0
    # Choose record['mastery'] based on correct.
    record["mastery"] = before + gain if correct else max(0, before - 2)
    # Choose counter based on correct.
    counter = "correct_count" if correct else "incorrect_count"
    # Set record[counter] from record.get(counter, 0) + 1.
    record[counter] = record.get(counter, 0) + 1
    # Use now.isoformat() to obtain record['last_seen'].
    record["last_seen"] = now.isoformat()
    # Use review_time(record['mastery'], now) to obtain due.
    due = review_time(record["mastery"], now)
    # A solution reached after retries comes up sooner, at most four times as often.
    if attempts and attempts > 1:
        # Set due from now + (due - now) / min(attempts, 4).
        due = now + (due - now) / min(attempts, 4)
    # Use due.isoformat() to obtain record['next_review'].
    record["next_review"] = due.isoformat()
    # Append dict(…) to record.setdefault('history', []).
    record.setdefault("history", []).append(dict(at=now.isoformat(), source_id=record["source_id"], correct=correct,
        completed=True, first_attempt_correct=correct and details.get('attempts', 1) == 1,  # Supply completed, first_attempt_correct.
        mastery_before=before, mastery_after=record['mastery'], next_review=record['next_review'], **details))  # Supply mastery_before, mastery_after, next_review.
    # Call logging.getLogger(__name__).info with 'Quiz result %s: %s'.
    logging.getLogger(__name__).info("Quiz result %s: %s", record["source_id"], correct)


def reset_mastery(record):
    """Clear the score and due date on the given record, preserving past attempts and counters."""
    # Set record['mastery'] to 0.
    record["mastery"] = 0
    # Set record['next_review'] to None.
    record["next_review"] = None


def priority(record, now=None):
    """Return a scheduling rank for this record at now (UTC by default). Unseen items come first, then due items, recent misses and lower scores."""
    # Set now from now or datetime.now(timezone.utc).
    now = now or datetime.now(timezone.utc)
    # Take this branch when not record.get('last_seen').
    if not record.get("last_seen"):
        # Unseen material gets the highest scheduling priority.
        return 0
    # Handle Type Error, Value Error during this operation.
    try:
        # Choose due based on record.get('next_review').
        due = datetime.fromisoformat(record["next_review"]) if record.get("next_review") else now
        # Take this branch when due.tzinfo is None.
        if due.tzinfo is None:
            # Use due.replace(tzinfo=timezone.utc) to obtain due.
            due = due.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):  # Handle (TypeError, ValueError) from the preceding operation.
        # Set due from now.
        due = now
    # Take this branch when due <= now.
    if due <= now:
        # A scheduled review is due.
        return 1
    # Use record.get('history', []) to obtain history.
    history = record.get("history", [])
    # Take this branch when history and (not history[-1].get('correct', True)).
    if history and not history[-1].get("correct", True):
        # Revisit a recent mistake before ordinary practice.
        return 2
    # Return 3 if record.get('mastery', 0) < 4 else 4.
    return 3 if record.get("mastery", 0) < 4 else 4


def select_question(records, rng=None):
    """Draw one active row from records, using rng for weighted sampling when supplied. Raise ValueError for an empty pool."""
    # Set rng from rng or random.
    rng = rng or random
    # Collect active from records.
    active = [row for row in records if row.get("active", True)]
    # Enforce the following requirement: No active questions match this selection.
    if not active:
        # Report Value Error.
        raise ValueError("No active questions match this selection.")
    # Ranks run from unseen to mastered. A larger weight makes a record more likely to appear.
    weight_by_rank = (20, 12, 6, 3, 1)
    # Keep each weight in the same position as its source record.
    weights = [weight_by_rank[priority(record)] for record in active]
    # The random API returns a list even when only one question is requested.
    return rng.choices(active, weights=weights, k=1)[0]
