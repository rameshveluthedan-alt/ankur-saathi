-- The class's medium of instruction (1 Dec 2026): 'hi' (Hindi medium, every account so far) or 'en' (English medium).
-- A teacher IS one class in this app (her children, grades and groups hang off her account), so the class's medium is kept with her account.
-- Set by the school leader (Profile, the leader's panel) or the operator (scripts/auth_admin.py --medium); the teacher sees it and does not change it.
-- The plans follow it: an English-medium class's maths plans, worksheets and printed sheets are in English. The app language (buttons and
-- menus) is a separate choice of the phone. Room is left for more languages (the CHECK lists them) and for a separate guide language later.
-- Idempotent: the app runs this itself on first use (backend/app/services/class_medium.py), like 13_school_consent.sql. Every existing account stays 'hi'.
ALTER TABLE teachers ADD COLUMN IF NOT EXISTS class_medium TEXT NOT NULL DEFAULT 'hi';
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'teachers_class_medium_check') THEN
        ALTER TABLE teachers ADD CONSTRAINT teachers_class_medium_check CHECK (class_medium IN ('hi', 'en'));
    END IF;
END $$;
