"""
The class's medium of instruction (1 Dec 2026): 'hi' (Hindi medium, the default and every account made before) or 'en' (English medium).
A teacher is one class in this app, so it is kept with her account. The school leader sets it for her school's teachers (and her own); the operator
sets it when making accounts (scripts/auth_admin.py --medium). The teacher sees it on Profile and does not change it: the plans follow it, so a tap
by mistake must never turn a class's lessons into a language it is not taught in. The app language (buttons, menus) is the phone's own setting;
at a sign-in it starts in the class's medium (pwa/src/services/language.js).

The column (db/schema/14_class_medium.sql) is added by the app on first use, once per process, like the consent table. Reading never fails: a
database where the column cannot be added answers 'hi', the medium every plan was made in before.
"""
from pathlib import Path

MEDIUMS = ("hi", "en")
DEFAULT = "hi"
_DDL = Path(__file__).resolve().parents[3] / "db" / "schema" / "14_class_medium.sql"
_ready = False


async def ensure_column(db) -> bool:
    """Add the column if it is missing (idempotent), once per process. Call it BEFORE a transaction starts. True when the column is there."""
    global _ready
    if not _ready:
        try:
            await db.execute(_DDL.read_text(encoding="utf-8"))
            _ready = True
        except Exception as e:                   # never let this break a sign-in or a plan: the class is then Hindi medium, as before
            print(f"   (class medium: the column could not be added: {type(e).__name__}: {e})")
    return _ready


def normalise(medium) -> str:
    v = str(medium or "").strip().lower()
    return v if v in MEDIUMS else DEFAULT


async def get(db, teacher_id) -> str:
    """'hi' or 'en' for this teacher's class ('hi' when unknown)."""
    if not teacher_id or not await ensure_column(db):
        return DEFAULT
    try:
        return normalise(await db.fetchval("SELECT class_medium FROM teachers WHERE id = $1", teacher_id))
    except Exception:
        return DEFAULT


async def set_medium(db, teacher_id, medium: str) -> str:
    """Set it; returns the value stored. ValueError for anything but 'hi' or 'en'. Who may set it is the caller's check."""
    v = str(medium or "").strip().lower()
    if v not in MEDIUMS:
        raise ValueError("The class medium is 'hi' (Hindi) or 'en' (English).")
    if not await ensure_column(db):
        raise RuntimeError("The class medium cannot be stored on this database.")
    await db.execute("UPDATE teachers SET class_medium = $2 WHERE id = $1", teacher_id, v)
    return v
