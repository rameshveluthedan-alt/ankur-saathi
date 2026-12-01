"""
Ankur Saathi — Pydantic Models
Request/response schemas for all API endpoints.
"""

from pydantic import BaseModel, Field
from typing import Literal, Optional
from datetime import date


# ============================================================================
# AUTH
# ============================================================================

class LoginRequest(BaseModel):
    employee_code: Optional[str] = Field(None, description="The 6-character employee code, for example MPT101 (letters and digits, capitals or small).")
    phone_hash: Optional[str] = Field(None, description="Legacy: an account made before employee codes was named 'hash_' + a phone number. Use employee_code.")
    pin: str = Field(..., description="The password (the field keeps its old name). New passwords are 6 to 12 letters or digits; a shared demo account has a fixed shorter one.")


class RegisterTeacherRequest(BaseModel):
    phone_hash: str
    school_code: str
    enrolled_grades: list[str]
    pin: str
    join_code: Optional[str] = None      # required when the school already exists: the admin shares it
    consent_version: Optional[str] = None   # required when the school is NEW: the version of the consent statement the person confirmed (pwa/src/services/consent.js)


class ConsentRequest(BaseModel):
    version: str                         # the version of the consent statement the admin read and confirmed


class ChangePinRequest(BaseModel):
    current_pin: str
    new_pin: str


class RegisterCommitRequest(BaseModel):
    teacher_id: str
    filename: Optional[str] = None
    rows: list[dict]


class LoginResponse(BaseModel):
    teacher_id: str
    school_code: str
    enrolled_grades: list[str]
    total_children: int
    token: Optional[str] = None
    role: str = "teacher"
    must_change_pin: bool = False
    is_demo: bool = False
    pin_fixed: bool = False
    employee_code: Optional[str] = None   # the account's own code, for the Profile page
    consent_needed: bool = False          # the school leader must confirm the consent statement before anything else (once)
    join_code: Optional[str] = None       # only when a registration (a practice database) created a new school
    expires_in_hours: Optional[float] = None
    class_medium: str = "hi"              # the class's medium of instruction, 'hi' or 'en' (1 Dec): the plans follow it; set by the school leader


class ClassMediumRequest(BaseModel):
    medium: str                           # 'hi' or 'en'


# ============================================================================
# PLAN — Competency Selection
# ============================================================================

class CompetencyNode(BaseModel):
    id: str
    name_en: str
    name_hi: str
    grade_level: str
    assessment_modality: str
    subdomain_name: str

class CompetencyTreeResponse(BaseModel):
    domain_id: str
    domain_name_hi: str
    competencies: list[CompetencyNode]

class CurriculumWeekResponse(BaseModel):
    week_number: int
    topic_title_hi: str
    competency_ids: list[str]
    notes: Optional[str] = None


# ============================================================================
# PLAN — Dainik Yojana Generation
# ============================================================================

class GeneratePlanRequest(BaseModel):
    competency_id: str = Field(..., description="Teacher-selected Lakshya competency ID")
    plan_date: date = Field(..., description="Date for this plan")
    domain_id: str = Field(..., description="'numeracy' or 'r1_literacy'")
    group_skills: Optional[dict[str, str]] = Field(None, description="Skills the teacher chose for the 'beginner' and 'proficient' groups; the Progressors' skill is competency_id. Without it each is derived from competency_id.")
    reteach_groups: Optional[list[str]] = Field(None, description="Groups the teacher chose to re-teach: their MAIN block is a focused re-teach and there is no separate re-teach block. An empty list means move on with every group. Omitted: the old way (a separate 5-minute block when yesterday's photos found mistakes).")
    replace: bool = Field(False, description="The teacher confirmed replacing the plan already made for this day and subject (the Plan screen's \"हाँ, बदलें\"). Without it an existing plan is never replaced: HTTP 409 plan_exists, before any paid call.")
    session_minutes: Optional[Literal[45, 60, 90]] = Field(None, description="How long the teacher has today (the Plan screen's time picker): the plan is laid out for this many minutes. Sent with each plan, never stored as a preference. Omitted: the teacher's stored teaching time (90 unless changed), so an older app is unchanged.")

    source: Optional[Literal["library"]] = Field(None, description="'library': built from the block library by code, no AI call (the Plan screen's quick plan). Omitted: the AI plan, as before.")


class OfflinePrepareItem(BaseModel):
    """One plan the phone may need offline: the same choices a plan request carries."""
    key: str = Field(..., max_length=200, description="The phone's own key for this choice, returned with the plan")
    competency_id: str
    plan_date: date
    group_skills: Optional[dict[str, str]] = None
    reteach_groups: Optional[list[str]] = None
    session_minutes: Literal[45, 60, 90]


class OfflineUploadRequest(BaseModel):
    """A plan the phone made with no connection (a plan the server prepared), sent when the phone is back online."""
    client_id: str = Field(..., min_length=4, max_length=80, description="Made on the phone for this plan: the same id again is answered 'duplicate', never stored twice")
    plan_date: date = Field(..., description="The day the plan was used")
    domain_id: str
    competency_id: str = Field(..., max_length=20)
    prepared_for: Optional[date] = Field(None, description="The day the server prepared it for (past the buffer it may be earlier)")
    made_at: Optional[str] = Field(None, max_length=40)
    result: dict = Field(..., description="The prepared plan as the phone has it: plan, groups, explainability")


class OfflinePrepareRequest(BaseModel):
    domain_id: str = Field(..., description="'numeracy' or 'r1_literacy'")
    items: list[OfflinePrepareItem] = Field(..., max_length=120, description="At most 120 plans in one request")


class GroupSnapshot(BaseModel):
    label: str
    count: int
    roll_numbers: list[int]
    target_competency_id: str
    target_competency_name_hi: str
    target_competency_name_en: Optional[str] = None    # the English name, shown when the teacher has chosen English (16 Nov)

class GeneratePlanResponse(BaseModel):
    plan_date: str
    domain_id: str
    selected_competency_id: str
    groups: list[GroupSnapshot]
    plan: dict  # The full Dainik Yojana JSON from Claude
    explainability: dict
    generation_time_ms: int


# ============================================================================
# REVIEW — Evidence Capture
# ============================================================================

class AdvanceReteachRequest(BaseModel):
    plan_date: date
    domain_id: str
    decisions: dict = Field(
        ..., 
        description="Per-group decisions: {'beginner': 'advance|reteach|not_sure', ...}"
    )
    stage: Literal['first', 'final'] = Field('first', description="'first': the judgment before looking at the children's work (Review step 1); 'final': the decision after it (step 3). Either is what tomorrow's plan suggests from.")

class ObservedAssessmentItem(BaseModel):
    roll_number: int
    competency_id: str
    status: str = Field(..., pattern="^(achieved|partially_achieved|not_achieved)$")

class ObservedAssessmentRequest(BaseModel):
    session_date: date
    items: list[ObservedAssessmentItem]

class ORFEntryRequest(BaseModel):
    session_date: date
    roll_number: int
    passage_id: Optional[str] = Field(None, description="The passage the child read: the one the Review showed (from GET /review/channels). None when no passage was shown; never a made-up id.")
    cwpm: int = Field(..., ge=0, le=200)
    error_count: int = Field(..., ge=0)
    error_types: Optional[list[str]] = None
    competency_id: Optional[str] = None       # the skill on today's plan; without it the score was read against L2.5.1 whatever the skill

class PhotoAnalysisRequest(BaseModel):
    session_date: date
    domain_id: str
    competency_id: str
    worksheet_level: str = Field(..., pattern="^(beginner|progressor|proficient)$")
    # Photos are sent as multipart form data, not in JSON body

class ChildAnalysisResult(BaseModel):
    roll_number: int
    accuracy: Optional[float] = None         # None when nothing could be scored (every problem copied differently or blank)
    status: str
    misconceptions: list[str]
    assessed_problems: Optional[int] = None  # how many problems the accuracy is out of (the CORE problems only, since 26 Nov)
    extras_attempted: int = 0                # the optional extras the child tried: shown beside the score, never in it (26 Nov)
    extras_correct: int = 0
    copy_errors: list[dict] = []             # problems the child copied differently: shown to the teacher, not scored
    needs_check: list[int] = []              # problems the AI was not sure it read: check them in the notebook
    reason: Optional[str] = None             # 'too_few_marked': under half the sheet's points could be marked; no level saved, photograph again (16 Nov)
    marked_points: Optional[int] = None      # the sheet's required points that could be marked (copied-wrongly ones are not)
    sheet_points: Optional[int] = None       # the sheet's required points (a writing task: one per checklist item)

class ReplaceResultsRequest(BaseModel):
    """"Use the new photos" (16 Nov): the children whose new sheets, read by the AI in that saved analysis, replace their earlier results."""
    teacher_id: str
    analysis_id: int
    rolls: list[int]

class MarkedProblem(BaseModel):
    number: int
    result: str = Field(..., pattern="^(right|wrong|blank)$")
    mistake: Optional[str] = None            # for a wrong answer: a mistake id of the group's skill, 'copied' (the child copied the question wrongly), or None (a slip, or not sure)


class MarkedChild(BaseModel):
    roll_number: int
    problems: list[MarkedProblem]


class MarkSheetsRequest(BaseModel):
    """The teacher marked these children's worksheets herself (no photo, no AI): the optional way beside the photo (handover item 25)."""
    teacher_id: str
    session_date: date
    domain_id: str
    competency_id: str
    worksheet_level: str
    children: list[MarkedChild] = Field(..., min_length=1, max_length=40)
    teacher_pre_judgment: Optional[str] = None
    on_duplicate: str = "replace"             # marking a sheet again replaces the day's result: she opened it again on purpose


class PhotoAnalysisResponse(BaseModel):
    children_analysed: int
    children_scored: Optional[int] = None    # children given a level in this run (the others: retake or nothing to mark)
    retake: list[int] = []                   # too few questions could be marked: photograph again (16 Nov)
    sheet_mismatch: Optional[dict] = None    # several sheets with the SAME different numbers: likely not today's worksheet (16 Nov)
    pending: dict = {}                       # roll -> the AI's reading of a new sheet for a child already marked today: "use the new photo", no new AI call
    today_group: Optional[dict] = None       # every photo result saved today for this group: children, rolls, group_accuracy, ai_recommendation
    analysis_id: Optional[int] = None        # the saved analysis (review_analyses.id), to replace from it
    group_accuracy: Optional[float] = None          # None: nobody assessed
    ai_recommendation: Optional[str] = None  # 'advance' or 'reteach'; None: nobody assessed
    misconceptions_detected: list[dict]
    discrepancy: Optional[dict] = None
    per_child: list[ChildAnalysisResult]
    skipped_duplicates: list[dict] = []      # children already analysed today: the earlier result was kept
    duplicates_in_batch: list[int] = []      # a child photographed twice in one batch: the clearer photo was used
    unknown_rolls: list[int] = []            # roll numbers that are not in this class
    outside_group_rolls: list[int] = []      # a sheet from another group than the one selected
    not_assessed: list[int] = []             # nothing on the sheet could be scored
    unreadable_sheets: int = 0               # sheets whose roll number could not be read
    copy_errors_excluded: int = 0            # problems left out of the scores because they were copied differently
    misconception_names: dict = {}           # {id: {"hi": ..., "en": ...}}: what each mistake means, shown beside its code (15 Nov)


# ============================================================================
# PROGRESS — Dashboard
# ============================================================================

class ChildProgressEntry(BaseModel):
    roll_number: int
    enrolled_grade: str
    numeracy_bpp: Optional[str] = None
    numeracy_competency_id: Optional[str] = None
    numeracy_competency_name_hi: Optional[str] = None
    numeracy_competency_name_en: Optional[str] = None
    literacy_bpp: Optional[str] = None
    literacy_competency_id: Optional[str] = None
    literacy_competency_name_hi: Optional[str] = None
    literacy_competency_name_en: Optional[str] = None
    numeracy_level_as_of: Optional[str] = None
    numeracy_level_source: Optional[str] = None
    literacy_level_as_of: Optional[str] = None
    literacy_level_source: Optional[str] = None

class BPPSummary(BaseModel):
    domain_id: str
    beginner_count: int
    progressor_count: int
    proficient_count: int

class ProgressDashboardResponse(BaseModel):
    bpp_summary: list[BPPSummary]
    children: list[ChildProgressEntry]
    reassessment_flags: dict


# ============================================================================
# BASELINE
# ============================================================================

class StartBaselineRequest(BaseModel):
    domain_id: str
    grade_levels: list[str] = Field(..., description="Which grades to assess")

class BaselineResultItem(BaseModel):
    roll_number: int
    competency_id: str
    status: str = Field(..., pattern="^(achieved|partially_achieved|not_achieved)$")
    channel: str = Field(..., pattern="^(written_photo|observed|oral_reading)$")

class SubmitBaselineRequest(BaseModel):
    domain_id: str
    results: list[BaselineResultItem]
