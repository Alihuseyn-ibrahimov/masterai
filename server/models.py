"""FastAPI request/response Pydantic modelləri (auth + çat)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, model_validator

from pipeline.models import Difficulty
from pipeline.summary import LessonSummary


class RegisterRequest(BaseModel):
    email: EmailStr
    # 8 simvol minimum — ümumi təhlükəsizlik gözləntisi (dildostu naxışı).
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)
    # Qapalı qeydiyyat (spec 2026-09-29 §4): tələbə kurs kodu ilə, müəllim
    # sahibin birdəfəlik dəvəti ilə. DƏQİQ BİRİ məcburidir.
    course_code: str | None = Field(default=None, max_length=32)
    invite_token: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def _exactly_one_entry(self) -> "RegisterRequest":
        has_code = bool(self.course_code and self.course_code.strip())
        has_invite = bool(self.invite_token and self.invite_token.strip())
        if has_code == has_invite:
            raise ValueError("Kurs kodu tələb olunur")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserInfo(BaseModel):
    """İstifadəçiyə qaytarılan hesab məlumatı — şifrə hash-i HEÇ VAXT daxil deyil."""

    id: int
    email: str
    display_name: str
    created_at: str
    is_teacher: bool
    is_admin: bool
    # Frontend sahib paneli linkini bununla göstərir. QORUMA serverdədir
    # (`get_platform_owner`) — bu bayraq yalnız görünüş üçündür.
    is_platform_owner: bool = False


class MeCourseInfo(BaseModel):
    """Cari istifadəçinin kursu — müəllim banneri (bitməyə ≤5 gün) üçün.
    `days_left` `owner` kursu üçün `None`-dur (müddət yoxdur)."""

    name: str
    status: str
    days_left: int | None
    is_open: bool
    profile: str
    # Faza 5 (white-label): sahib panelindən verilir, yoxdursa loqo yoxdur.
    logo_url: str | None = None
    # Tələbənin qeydiyyatda yazdığı kod. YALNIZ müəllimə qaytarılır (tələbədə
    # `None`): kodu bilən istənilən adam kursa tələbə kimi qeydiyyatdan keçir.
    join_code: str | None = None


class AuthResponse(BaseModel):
    token: str
    user: UserInfo


class WsTicketResponse(BaseModel):
    ticket: str
    expires_in: int


class CreateChatRequest(BaseModel):
    kind: Literal["direct", "group"]
    name: str | None = Field(default=None, max_length=100)
    peer_user_id: int | None = None

    @model_validator(mode="after")
    def _validate_kind_specific_fields(self):
        if self.kind == "group" and not self.name:
            raise ValueError("Qrup çatı üçün 'name' tələb olunur")
        if self.kind == "direct" and self.peer_user_id is None:
            raise ValueError("Direct çat üçün 'peer_user_id' tələb olunur")
        return self


class ChatInfo(BaseModel):
    id: int
    kind: str
    name: str | None
    created_by: int
    created_at: str
    # Dəvət kodu YALNIZ çatı yaradana göstərilir (bax `app.py`,
    # `_chat_info_for`). Adi üzvə `None` qayıdır — kodu paylaşmaq
    # müəllimin qərarıdır, üzv onu kənara ötürə bilməməlidir.
    # Şəxsi çatda kod anlayışı yoxdur, ona görə orada da `None`.
    invite_code: str | None = None


class JoinByCodeRequest(BaseModel):
    """Kod ilə qoşulma istəyi. Uzunluq sərhədi qəsdən genişdir —
    normallaşdırma defis/boşluq da qəbul edir (`K7M-3QX`)."""

    code: str = Field(default="", max_length=32)


class JoinRequestResult(BaseModel):
    """İstək göndərildikdən sonra tələbəyə qayıdan cavab.

    `chat_id` QƏSDƏN YOXDUR: cavabda olsa, kod ilə ID arasında xəritə
    qurmaq və hansı ID-lərin «canlı» olduğunu öyrənmək olardı.
    """

    chat_name: str | None
    status: str


class JoinRequestRow(BaseModel):
    """Müəllimin gözləyənlər siyahısındakı bir sətir — ID yox, AD."""

    user_id: int
    display_name: str
    created_at: str


class ApproveJoinRequestsRequest(BaseModel):
    """Toplu təsdiq — «Hamısını təsdiqlə» düyməsi bir sorğu göndərir."""

    user_ids: list[int] = Field(default_factory=list)


class ApproveJoinRequestsResult(BaseModel):
    """REAL təsdiqlənənlər — sorğuda göndərilənlər yox.

    Gözləyən istəyi olmayan `user_id` siyahıya düşmür, yəni bu
    endpoint ilə kimisə «zorla» çata salmaq mümkün deyil.
    """

    approved_user_ids: list[int]


class InviteCodeInfo(BaseModel):
    invite_code: str


class QuizStartRequest(BaseModel):
    material_id: int


class QuizSessionInfo(BaseModel):
    chat_id: int
    material_id: int
    question_ids: list[int]
    current_index: int
    status: str


class MaterialInfo(BaseModel):
    id: int
    chat_id: int
    uploaded_by: int
    kind: str
    location: str
    label: str | None
    status: str
    created_at: str


class SendFriendRequestRequest(BaseModel):
    addressee_email: str | None = None
    addressee_user_id: int | None = None

    @model_validator(mode="after")
    def _exactly_one_target(self):
        if (self.addressee_email is None) == (self.addressee_user_id is None):
            raise ValueError("'addressee_email' VƏ YA 'addressee_user_id' — dəqiq biri tələb olunur")
        return self


class FriendshipInfo(BaseModel):
    id: int
    requester_id: int
    addressee_id: int
    status: str
    created_at: str
    responded_at: str | None


class QuestionSetInfo(BaseModel):
    id: int
    subject: str
    title: str
    status: str
    material_kind: str
    material_location: str
    error: str | None
    question_count: int
    created_by: int
    created_at: str
    # Kurs profili (spec 2026-09-29 §5): `practice` hər yerdə, `reading`
    # yalnız ev tapşırığında (mətn tələbənin qarşısında olanda).
    profile: str = "exam_prep"
    bank_kind: str = "practice"
    # Müəllimin istədiyi çətinlik bölgüsü «asan/orta/çətin» faizləri ilə,
    # məs. «30/50/20». Faza 2-dən (2026-10-30) əvvəlki banklarda None.
    difficulty_mix: str | None = None


class LiveQuestionInfo(BaseModel):
    """Sual bankının BİR sualının TAM (düzgün cavab+izah daxil) məlumatı —
    yalnız müəllim redaktə ekranı üçün (bax Sual redaktə/təsdiq ekranı,
    Faza 5). Sessiya/tapşırıq zamanı oyunçulara göndərilən yük (`_question_
    payload`) BUNDAN QƏSDƏN fərqlidir — cavab sızmasın deyə."""

    id: int
    question_set_id: int
    question: str
    options: list[str]
    correct_index: int
    explanation: str
    created_at: str
    difficulty: Difficulty | None = None
    # Mövzu etiketi (Faza 2 PR 2) - zəif mövzu analizi üçün.
    topic: str | None = None
    # Kənar mənbənin (Notion) sabit açarı; AI suallarında None.
    external_id: str | None = None
    # Gün 15: PyTorch ilə öyrədilmiş modelin proqnozu (model faylı yoxdursa None).
    predicted_correct: float | None = None
    predicted_difficulty: Difficulty | None = None


class UpdateQuestionRequest(BaseModel):
    """`pipeline.models.MCQQuestion`-un eyni məhdudiyyətləri (5 variant,
    0-4 düzgün cavab indeksi) — AI-nin çıxardığı formatla uyğunluğu
    qorumaq üçün."""

    question: str
    options: list[str] = Field(min_length=5, max_length=5)
    correct_index: int = Field(ge=0, le=4)
    explanation: str
    # Göndərilməsə səviyyə dəyişmir (Faza 2-dən əvvəlki client).
    difficulty: Difficulty | None = None


class ImportedQuestion(BaseModel):
    """Hazır (AI-sız) sual - `MCQQuestion`-un eyni məhdudiyyətləri."""

    # Notion sətrinin ID-si kimi sabit açar: təkrar idxalda sual YENİLƏNİR,
    # ikinci dəfə yaranmır. Kumulyativ quizə də bu açarla keçir.
    external_id: str | None = Field(default=None, min_length=1, max_length=100)
    question: str = Field(min_length=1, max_length=4000)
    options: list[str] = Field(min_length=5, max_length=5)
    correct_index: int = Field(ge=0, le=4)
    explanation: str = Field(default="", max_length=4000)
    difficulty: Difficulty | None = None
    topic: str | None = Field(default=None, max_length=60)

    @model_validator(mode="after")
    def _options_not_blank(self) -> "ImportedQuestion":
        if any(not option.strip() for option in self.options):
            raise ValueError("Variant boş ola bilməz")
        if len({option.strip() for option in self.options}) < 5:
            raise ValueError("Variantlar təkrarlanmamalıdır")
        return self


class ImportQuestionsRequest(BaseModel):
    """`POST /live/question-sets/import`. `question_set_id` verilsə suallar
    o (idxal olunmuş) banka yazılır, verilməsə yeni bank yaranır."""

    title: str = Field(min_length=1, max_length=200)
    subject: str
    # Haradan gəldiyi (məs. Notion linki) - yalnız göstərmək üçün.
    source: str | None = Field(default=None, max_length=500)
    question_set_id: int | None = None
    questions: list[ImportedQuestion] = Field(min_length=1, max_length=300)
    # True: bankda olub bu siyahıda OLMAYAN açarlı suallar silinir
    # (Notion-dan silinən sual MasterAI-dan da getsin).
    prune: bool = False

    @model_validator(mode="after")
    def _unique_keys(self) -> "ImportQuestionsRequest":
        keys = [q.external_id for q in self.questions if q.external_id]
        if len(keys) != len(set(keys)):
            raise ValueError("external_id təkrarlanır")
        return self


class ImportQuestionsResult(BaseModel):
    question_set: QuestionSetInfo
    created: int
    updated: int
    deleted: int


class NotionSyncRequest(BaseModel):
    """`POST /live/notion/sync`. `lessons` verilməsə BÜTÜN dərslər."""

    lessons: list[int] | None = Field(default=None, max_length=100)


class NotionSyncLesson(BaseModel):
    lesson: int
    question_set: QuestionSetInfo
    new_bank: bool
    created: int
    updated: int
    deleted: int


class NotionSkippedRow(BaseModel):
    key: str | None
    lesson: int | None
    error: str


class NotionStatusRequest(BaseModel):
    status: Literal["Hazır", "Qaralama", "Arxiv"]


class NotionStatusResult(BaseModel):
    key: str
    status: str
    updated: int


class NotionSyncResult(BaseModel):
    lessons: list[NotionSyncLesson]
    # Hazır sualı olmayan dərslər (hamısı Qaralama/Arxiv) - bankına toxunulmur.
    empty_lessons: list[int]
    skipped: list[NotionSkippedRow]


class CumulativeQuizRequest(BaseModel):
    """`POST /live/question-sets/cumulative`: əvvəlki dərslərin banklarından
    yeni quiz bankı. `source_question_set_ids` DƏRS SIRASI ilədir -
    SONUNCU ən son keçilmiş dərsdir və ona `recent_percent` pay düşür."""

    title: str = Field(min_length=1, max_length=200)
    source_question_set_ids: list[int] = Field(min_length=1, max_length=60)
    question_count: int = Field(default=12, ge=3, le=30)
    recent_percent: int = Field(default=40, ge=0, le=100)
    easy_percent: int = Field(default=30, ge=0, le=100)
    medium_percent: int = Field(default=50, ge=0, le=100)
    hard_percent: int = Field(default=20, ge=0, le=100)
    # Son neçə kumulyativ quizin sualları təkrarlanmasın (0 = söndür).
    exclude_recent_quizzes: int = Field(default=2, ge=0, le=10)

    @model_validator(mode="after")
    def _check(self) -> "CumulativeQuizRequest":
        if len(set(self.source_question_set_ids)) != len(self.source_question_set_ids):
            raise ValueError("Bank təkrarlanır")
        if self.easy_percent + self.medium_percent + self.hard_percent != 100:
            raise ValueError("Çətinlik faizlərinin cəmi 100 olmalıdır")
        return self


class CumulativeQuizResult(BaseModel):
    question_set: QuestionSetInfo
    # Hər mənbə bankdan neçə sual düşdü (sorğudakı sıra ilə).
    per_source: list[int]


class QualityFinding(BaseModel):
    """Auditin BİR şübhə əlaməti. `question_number` 1-dən başlayır və
    `GET /live/question-sets/{id}/questions` cavabının SIRASI ilə eyni
    olur; dəstin bütününə aid tapıntıda (məs. mövqe əyriliyi) `None`."""

    code: str
    # `pipeline.quality.Severity`-nin DƏYƏRİ (`yuksek`/`orta`/`asagi`),
    # enum-un özü yox — client Python enum-unu oxuya bilmir.
    severity: str
    message: str
    question_number: int | None


class QuestionSetQuality(BaseModel):
    """Sual bankının keyfiyyət auditi.

    DİQQƏT — bunun nə OLMADIĞI vacibdir: audit cavabın faktiki olaraq
    doğru olduğunu DEMİR (bax `pipeline/quality.py` modul qeydi).
    Məqsəd müəllimi əvəz etmək yox, onun vaxtını ən şübhəli suala
    yönəltməkdir."""

    question_count: int
    findings: list[QualityFinding]
    # Sual nömrələri, ən şübhəlidən başlayaraq.
    review_order: list[int]


class CreateLiveSessionRequest(BaseModel):
    question_set_id: int
    # MƏCBURİDİR: sessiya artıq bir sinfə (qrup çatına) bağlıdır.
    # DB sütunu isə nullable qalır — köhnə (PIN) sessiyalar çatsızdır
    # və tarixçədə oxunmalıdır.
    chat_id: int


class LiveSessionInfo(BaseModel):
    id: int
    question_set_id: int
    # PIN 2026-09-11-də çıxarılmış, 2026-10-30-da qayıtmışdır: hesabsız
    # tələbə PIN və ya `qosul.html?pin=...` linki ilə qonaq kimi qoşulur.
    # 09-11 - 10-30 arası yaradılmış sessiyalarda boş sətirdir.
    pin: str = ""
    status: str
    current_question_index: int
    created_at: str
    # Köhnə sessiyalarda hər ikisi `None` olur.
    chat_id: int | None = None
    created_by: int | None = None


class RecentLiveSession(BaseModel):
    """Müəllimin siniflərindəki son sessiyalar: Telegram botu nəticəni izləsin."""

    id: int
    status: str
    title: str
    created_at: str


class ChatLiveSessionInfo(BaseModel):
    """Çatda görünən sessiya kartı.

    `pin` YALNIZ müəllimə qaytarılır (başqalarına `None`): sinif üzvü
    PIN-ə ehtiyac duymur, «Qoşul» düyməsi ilə hesabla girir. PIN
    müəllimin sinifdən kənar tələbələrə paylaşması üçündür.
    """

    session_id: int
    status: str
    title: str
    subject: str
    started_by: str
    # Client bunu ÖZ istifadəçi ID-si ilə müqayisə edir: sessiyanı
    # başladan müəllim konsola, qalanları oynamağa gedir. Adla
    # müqayisə kövrəkdir - eyni adlı iki müəllim ola bilər.
    started_by_user_id: int | None = None
    pin: str | None = None


class LivePinLookup(BaseModel):
    """`qosul.html` PIN-i ad soruşmazdan ƏVVƏL yoxlayır: səhv PIN-lə
    ad yazdırıb sonra rədd etmək tələbəni çaşdırar. Sessiya ID-si
    QAYTARILMIR — qonaq ona yalnız PIN ilə çatır."""

    title: str
    subject: str
    status: str


class LiveRankingRow(BaseModel):
    rank: int
    participant_id: int
    display_name: str
    score: int


class LiveQuestionReport(BaseModel):
    index: int
    question: str
    correct_index: int
    correct_count: int
    total_answers: int
    most_common_wrong_index: int | None
    # 2026-10-30-dan əvvəl saxlanmış hesabatlarda yoxdur.
    difficulty: Difficulty | None = None


class DifficultyStat(BaseModel):
    """Səviyyə üzrə nəticə: `level=None` — səviyyəsiz (köhnə) suallar."""

    level: Difficulty | None
    question_count: int
    correct_count: int
    total_answers: int


class LiveSessionReport(BaseModel):
    session_id: int
    total_questions: int
    rankings: list[LiveRankingRow]
    per_question: list[LiveQuestionReport]
    by_difficulty: list[DifficultyStat] = []


class InsightTopic(BaseModel):
    lesson: int | None
    topic: str
    question_count: int
    correct: int
    answers: int
    percent: int | None


class InsightWeakTopic(BaseModel):
    lesson: int | None
    topic: str
    correct: int
    answers: int


class InsightStudent(BaseModel):
    participant_id: int
    user_id: int | None
    display_name: str
    answered: int
    correct: int
    percent: int | None
    weak_topics: list[InsightWeakTopic]


class FlaggedQuestion(BaseModel):
    """`reason`: `nobody_correct` (açar səhv ola bilər) və ya `distractor_wins`
    (bir səhv variant düzgündən çox seçilib). `key` Notion-dakı «Açar»dır."""

    index: int
    key: str | None
    question: str
    reason: Literal["nobody_correct", "distractor_wins"]
    correct: int
    answers: int
    correct_letter: str | None
    top_wrong_letter: str | None
    top_wrong_count: int


class LiveSessionInsights(BaseModel):
    """Mentor üçün: mövzu üzrə nəticə (ən zəif əvvəl), tələbələrin zəif
    mövzuları və sinfin <60% aldığı, təkrar izah olunmalı mövzular."""

    session_id: int
    topics: list[InsightTopic]
    students: list[InsightStudent]
    reteach: list[InsightTopic]
    flagged: list[FlaggedQuestion] = []


class CreateHomeworkAssignmentRequest(BaseModel):
    chat_id: int
    question_set_id: int
    due_date: str


class HomeworkAssignmentInfo(BaseModel):
    id: int
    chat_id: int
    question_set_id: int
    due_date: str
    created_by: int
    created_at: str
    completed_count: int
    total_members: int


class HomeworkQuestionPayload(BaseModel):
    index: int
    total: int
    question: str
    options: list[str]


class HomeworkAttemptState(BaseModel):
    attempt_id: int
    status: str
    current_question_index: int
    score: int
    # `None` — cəhd artıq tamamlanıb, göstəriləcək sual yoxdur.
    question: HomeworkQuestionPayload | None
    # Reading bankı: sualların ÜSTÜNDƏ göstərilən mətn; digərlərində None.
    passage: str | None = None


class HomeworkAnswerRequest(BaseModel):
    question_index: int
    chosen_index: int


class HomeworkAnswerResult(BaseModel):
    is_correct: bool
    correct_index: int
    explanation: str
    # `None` — bu, sonuncu sual idi, cəhd tamamlandı.
    next_question: HomeworkQuestionPayload | None


# Sokratik köməkçi (Faza 2 PR 1) — YALNIZ ev tapşırığında, canlı sessiyada YOX.
class HomeworkHintRequest(BaseModel):
    question_index: int
    chosen_index: int


class HomeworkHintResult(BaseModel):
    is_correct: bool
    # Cavab düzgündürsə hint yoxdur - tələbə birbaşa `POST .../answer` çağırır.
    hint: str | None = None


class HomeworkReportRow(BaseModel):
    student_id: int
    display_name: str
    status: Literal["gözləyir", "davam edir", "tamamlanıb"]
    score: int | None


# Ödəniş izləməsi (Faza 3 PR 3) — əl ilə qeyd, onlayn kartla ödəniş YOX.
_MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"


class PaymentFeeSet(BaseModel):
    student_id: int
    monthly_amount: int = Field(ge=0, le=100000)


class MarkPaymentRequest(BaseModel):
    student_id: int
    month: str = Field(pattern=_MONTH_PATTERN)
    # `None` — fee-dəki məbləğdən götürülür.
    amount: int | None = Field(default=None, ge=0, le=100000)


class RemindPaymentRequest(BaseModel):
    month: str = Field(pattern=_MONTH_PATTERN)


class PaymentRow(BaseModel):
    student_id: int
    display_name: str
    # `None` — bu tələbə üçün hələ aylıq məbləğ təyin olunmayıb, borc
    # siyahısına düşmür (uydurma borc göstərmək yanlış olardı).
    monthly_amount: int | None
    paid: bool
    paid_amount: int | None
    paid_at: str | None


class PaymentsOut(BaseModel):
    month: str
    rows: list[PaymentRow]


# Kurs Kassası (2026-11-15) - kurs rəhbərinin bütün qrupları üzrə pul mənzərəsi.
ExpenseCategory = Literal["Müəllim maaşı", "İcarə", "Reklam", "Kommunal", "Digər"]


class ExpenseCreate(BaseModel):
    month: str = Field(pattern=_MONTH_PATTERN)
    category: ExpenseCategory
    amount: int = Field(gt=0, le=1000000)
    note: str = Field(default="", max_length=200)


class ExpenseOut(BaseModel):
    id: int
    month: str
    category: str
    amount: int
    note: str
    created_at: str


class ReceiptReadRequest(BaseModel):
    text: str = Field(min_length=5, max_length=4000)


class ReceiptCandidate(BaseModel):
    chat_id: int
    chat_name: str
    student_id: int
    display_name: str
    monthly_amount: int | None
    paid: bool                  # qəbzin ayı üçün artıq «ödədi» qeydi var


class ReceiptReadOut(BaseModel):
    """Oxunmuş qəbz TƏKLİFDİR: «Ödədi» yalnız rəhbər təsdiqləyəndə yazılır."""
    found: bool
    source: str                 # llm | rules | none
    dropped: list[str]          # mətndə tapılmadığı üçün atılan sahələr
    amount: float | None = None
    date: str | None = None
    payer: str | None = None
    card_last4: str | None = None
    student: str | None = None
    month: str | None = None    # «YYYY-AA»
    candidates: list[ReceiptCandidate] = []


class KassaImportIssue(BaseModel):
    row: int                    # fayldakı sətir nömrəsi (Excel-dəki kimi); 0 = bütün fayl
    column: str | None = None
    message: str


class KassaImportOut(BaseModel):
    """Import əvvəl YOXLANIR (`applied=False`), xəta yoxdursa rəhbər təsdiqləyir."""
    applied: bool
    rows: int = 0
    columns: list[str] = []
    groups_new: list[str] = []
    groups_existing: list[str] = []
    students_new: int = 0
    students_matched: int = 0
    fees: int = 0
    payments: int = 0
    paid_total: int = 0
    unpaid_months: int = 0
    debt_total: int = 0
    errors: list[KassaImportIssue] = []
    warnings: list[KassaImportIssue] = []


class KassaStudentRequest(BaseModel):
    chat_id: int
    student_id: int
    month: str = Field(pattern=_MONTH_PATTERN)


class KassaDebtor(BaseModel):
    chat_id: int
    chat_name: str
    student_id: int
    display_name: str
    amount: int  # bu ay üçün QALAN borc
    # Qismən ödəniş: bu ay artıq ödənən hissə (0 = heç ödəməyib).
    paid_amount: int = 0
    days_overdue: int
    unpaid_months: int
    last_paid_month: str | None
    # 2+ ay ödəmir: çox vaxt artıq gedib, zəng lazımdır.
    likely_left: bool


class KassaChat(BaseModel):
    chat_id: int
    chat_name: str
    students: int
    expected: int
    collected: int


class KassaCategory(BaseModel):
    category: str
    amount: int


class KassaMonth(BaseModel):
    month: str
    expected: int
    collected: int
    expenses: int
    net: int


class KassaOut(BaseModel):
    month: str
    expected: int
    collected: int
    outstanding: int
    collection_rate: float | None
    expenses_total: int
    net: int
    debtors: list[KassaDebtor]
    by_chat: list[KassaChat]
    expenses_by_category: list[KassaCategory]
    expenses: list[ExpenseOut]
    trend: list[KassaMonth]
    # Məbləği təyin olunmamış tələbələr: kassaya düşmür, rəhbər bilməlidir.
    students_without_fee: int


# Tapşırıq müzakirəsi (Faza 3 PR 2) — sinif çatından AYRI mövzu.
class HomeworkDiscussionCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class HomeworkDiscussionMessage(BaseModel):
    id: int
    assignment_id: int
    sender_id: int
    display_name: str
    content: str
    created_at: str


class MyAssignmentInfo(BaseModel):
    assignment_id: int
    chat_id: int
    subject: str
    title: str
    due_date: str
    status: Literal["gözləyir", "davam edir", "tamamlanıb"]
    score: int | None
    # Xalın MƏXRƏCİ. Bunsuz «8 düzgün» tələbəyə heç nə demir; həm də
    # başlamazdan əvvəl neçə sual olduğunu bilmək vaxt planlaması üçün
    # lazımdır.
    question_count: int


class SetTeacherRequest(BaseModel):
    """Admin-in başqa bir istifadəçini müəllim edib/etməməsi üçün
    (bax `app.py`, `POST /admin/teachers` — yalnız `is_admin`)."""

    email: str
    is_teacher: bool


class ChatMemberInfo(BaseModel):
    user_id: int
    display_name: str


class HistoryEntry(BaseModel):
    """Fərdi tələbə tarixçəsi sətri — canlı sessiya VƏ ev tapşırığı
    nəticələri eyni xronoloji siyahıda birləşdirilir (bax `app.py`,
    `_history_entries_for_student`)."""

    kind: Literal["live", "homework"]
    subject: str
    title: str
    score: int
    total_questions: int
    date: str
    chat_id: int | None = None
    session_id: int | None = None


class TopicStat(BaseModel):
    """Bir mövzu üzrə tələbənin faizi (Faza 2 PR 2 - zəif mövzu analizi)."""

    topic: str
    correct: int
    total: int
    percent: int


class TopicStatsOut(BaseModel):
    """`GET /me/topics` — ən azı 2 cavabı olan mövzular. Aradakı (60-80%)
    heç bir siyahıya düşmür, bax `server/topic_stats.py`."""

    strong: list[TopicStat]
    weak: list[TopicStat]


class WeeklyPercent(BaseModel):
    """Faza 3 PR 1 - İnkişaf qrafikləri. `week_start` ISO tarixdir
    (bazar ertəsi), bax `server/progress_stats.py`."""

    week_start: str
    correct: int
    total: int
    percent: int


class SubjectPercent(BaseModel):
    subject: str
    correct: int
    total: int
    percent: int


class AttendanceStat(BaseModel):
    attended: int
    total: int
    # Dərs yoxdursa `None` - uydurma 0% göstərmək yanlış olardı.
    percent: int | None = None


class ProgressOut(BaseModel):
    """`GET /me/progress` (tələbə) və `GET /live/chats/{chat_id}/progress`
    (müəllim, sinif üzrə) - EYNİ forma."""

    weekly: list[WeeklyPercent]
    by_subject: list[SubjectPercent]
    attendance: AttendanceStat


class LeaderboardRow(BaseModel):
    """Çat-üzrə liderlik lövhəsi sətri.

    2026-09-11-ə qədər YALNIZ ev tapşırığı xalları sayılırdı, çünki
    canlı sessiyalar heç bir çata bağlı deyildi. Sessiya çata
    bağlandıqdan sonra hər iki mənbə sayılır.

    Sıralama CƏMİYƏ görədir, amma komponentlər ayrıca qaytarılır —
    tələbə hansı sahədə geridə qaldığını görməlidir.
    """

    user_id: int
    display_name: str
    homework_score: int
    live_score: int
    total_score: int
    rank: int


class BadgeInfo(BaseModel):
    """Bir nailiyyət nişanının vəziyyəti — `earned=False` olanda
    `earned_at=None` (bax Faza 6 dizayn sənədi, 5 sabit `badge_type`)."""

    badge_type: str
    earned: bool
    earned_at: str | None


class CourseDeadline(BaseModel):
    """Bitmə xəbərdarlığı sətri (n8n → Telegram, spec 2026-09-29 §2)."""

    id: int
    name: str
    status: str
    days_left: int
    ends_at: str | None


class AdminStatsInfo(BaseModel):
    users_total: int
    materials_total: int
    materials_ready: int
    materials_failed: int
    questions_total: int
    quiz_sessions_total: int
    friendships_accepted: int
    # Bitməyə ≤5 gün qalan açıq kurslar və müddəti keçib bağlanmış kurslar.
    expiring_courses: list[CourseDeadline] = []
    expired_courses: list[CourseDeadline] = []


# ---- Müəllim konsolunun xülasəsi ----
# Bu məlumatların hamısı bazada onsuz da var idi; müəllim onları görmək
# üçün üç ayrı səhifəni gəzməli olurdu. Endpoint yalnız bir yerə yığır.


class QuestionSetCounts(BaseModel):
    ready: int
    processing: int
    failed: int
    total: int


class NextDueAssignment(BaseModel):
    assignment_id: int
    title: str
    due_date: str
    started: int


class HomeworkSummary(BaseModel):
    active: int
    next_due: NextDueAssignment | None


class LastSessionSummary(BaseModel):
    session_id: int
    title: str
    status: str
    participants: int
    created_at: str


class TeacherSummary(BaseModel):
    question_sets: QuestionSetCounts
    homework: HomeworkSummary
    last_session: LastSessionSummary | None


# ---- Sahib paneli (spec 2026-09-29 §3) ----------------------------------


class CourseActivity(BaseModel):
    """Son 7 gün — mövcud cədvəllərdən sayılır (yeni izləmə kodu yoxdur)."""

    sessions: int
    question_sets: int
    answers: int
    messages: int


class OwnerCourseInfo(BaseModel):
    id: int
    name: str
    profile: str
    status: str
    is_open: bool
    days_left: int | None
    trial_ends_at: str | None
    paid_until: str | None
    seat_limit: int | None
    students_active: int
    teachers: int
    upload_limit_student: int
    upload_limit_teacher: int
    join_code: str | None
    activity_7d: CourseActivity
    last_activity: str | None
    logo_url: str | None = None


class CreateCourseRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    profile: Literal["exam_prep", "english"]
    trial_days: int = Field(default=30, ge=1, le=365)
    seat_limit: int | None = Field(default=None, ge=1, le=10000)


class CoursePaymentRequest(BaseModel):
    # Bir ay = 30 gün (proqnozlaşdırıla bilən; təqvim ayı fərqli uzunluqdadır).
    months: int = Field(ge=1, le=12)


class UpdateCourseRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    seat_limit: int | None = Field(default=None, ge=1, le=10000)
    upload_limit_student: int | None = Field(default=None, ge=0, le=1000)
    upload_limit_teacher: int | None = Field(default=None, ge=0, le=1000)
    # Faza 5 (white-label): kursun loqosu. `clear_logo=True` onu silir -
    # `logo_url=None` özü "dəyişmə" demək olduğu üçün silmək ayrı sahədir.
    logo_url: str | None = Field(default=None, min_length=1, max_length=500)
    clear_logo: bool = False

    @model_validator(mode="after")
    def _logo_url_is_http(self) -> "UpdateCourseRequest":
        if self.logo_url and not self.logo_url.startswith(("http://", "https://")):
            raise ValueError("logo_url http(s) linki olmalıdır")
        return self


class JoinCodeInfo(BaseModel):
    join_code: str


class TeacherInviteInfo(BaseModel):
    """Xam token YALNIZ bu cavabda bir dəfə görünür — bazada hash-dir."""

    token: str
    expires_at: str


class AuditLogRow(BaseModel):
    id: int
    at: str
    course_id: int | None
    course_name: str | None
    action: str
    details: str
    owner_name: str | None



class SummaryInfo(BaseModel):
    """Dərs xülasəsi (Faza 3, 2026-10-30). `content` yalnız `ready`-də var.
    Tələbəyə YALNIZ dərc olunmuş xülasə qaytarılır (bax `summary_store`)."""

    id: int
    question_set_id: int
    title: str
    subject: str
    status: str
    error: str | None = None
    content: LessonSummary | None = None
    chat_id: int | None = None
    chat_name: str | None = None
    published_at: str | None = None
    updated_at: str


class PublishSummaryRequest(BaseModel):
    chat_id: int


class LessonCreate(BaseModel):
    """Dərs cədvəli (MasterAI Classroom, gün 1). `starts_at` saat qurşağı
    ilə ISO vaxtdır; brauzer yerli vaxtı UTC-yə çevirib göndərir."""

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    starts_at: datetime
    duration_min: int = Field(default=90, ge=15, le=300)
    mode: Literal["online", "offline"] = "online"


class LessonUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    starts_at: datetime | None = None
    duration_min: int | None = Field(default=None, ge=15, le=300)
    mode: Literal["online", "offline"] | None = None
    notes: str | None = Field(default=None, max_length=100_000)


class LessonInfo(BaseModel):
    id: int
    chat_id: int
    chat_name: str | None = None
    title: str
    description: str
    starts_at: str
    duration_min: int
    mode: str
    status: str
    notes: str
    started_at: str | None = None
    ended_at: str | None = None
    attended: bool = False
    # Gün 4: dərs mətnindən yaradılan sual bankı (yalnız müəllimə lazımdır).
    question_set_id: int | None = None
    # Faza 4 PR 2: video yazısı (LiveKit Egress). `None` = heç vaxt başlanmayıb.
    recording_status: str | None = None
    recording_url: str | None = None


class ReviewIssueOut(BaseModel):
    agent: str          # "fact_checker" | "pedagogue"
    agent_label: str    # «Fakt yoxlayıcı», «Metodist»
    text: str


class ReviewSuggestionOut(BaseModel):
    question: str
    options: list[str]
    correct_index: int
    explanation: str = ""


class QuestionReviewOut(BaseModel):
    question_id: int
    verdict: str        # "ok" | "fix" | "unchecked"
    issues: list[ReviewIssueOut]
    suggestion: ReviewSuggestionOut | None = None


class QuestionSetReview(BaseModel):
    """AI yoxlama komandasının bank üzrə nəticəsi (gün 10)."""

    status: str         # "none" | "processing" | "ready" | "failed"
    error: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    items: list[QuestionReviewOut] = []


class TutorTurn(BaseModel):
    """Söhbətin bir addımı (gün 9). Tarixçəni brauzer saxlayır və göndərir."""

    role: Literal["user", "tutor"]
    text: str = Field(max_length=4000)


class TutorAsk(BaseModel):
    """AI tutora sual (gün 8). `lesson_id` verilsə yalnız o dərs üzrə."""

    question: str = Field(min_length=3, max_length=500)
    lesson_id: int | None = None
    # Gün 9: son addımlar (davam sualı üçün). Çox göndərilsə yalnız son 6-sı işlənir.
    history: list[TutorTurn] = Field(default_factory=list, max_length=20)


class TutorQuizOut(BaseModel):
    question: str
    options: list[str]
    correct_index: int
    explanation: str = ""


class TutorSource(BaseModel):
    title: str
    lesson_id: int | None = None
    summary_id: int | None = None


class TutorReply(BaseModel):
    found: bool
    answer: str
    sources: list[TutorSource]
    # Sinifdə hələ heç bir material yoxdur (axtarılası heç nə yoxdur).
    no_material: bool = False
    # Gün 9: "answer" | "quiz" | "not_found" | "offtopic" | "no_material"; gün 20: "blocked".
    kind: str = "answer"
    quiz: TutorQuizOut | None = None
    # Gün 20: qoruyucu qayda tələbəyə bir şey bildirir (məs. şəxsi məlumat AI-a göndərilmədi).
    notice: str = ""


class LessonAttendRequest(BaseModel):
    """Sinif dərsində davamiyyət QR koddan gəlir (gün 6)."""

    code: str | None = Field(default=None, max_length=32)


class LiveJoinQr(BaseModel):
    """Proyektor rejimində böyük QR: PIN linki (`qosul.html?pin=`).
    Kod sirr DEYİL - PIN onsuz da ekrandadır, QR sadəcə yazmağı qısaldır."""

    pin: str
    url: str
    svg: str


class LessonQr(BaseModel):
    """Müəllimin ekranındakı QR (gün 6). `svg` serverdə yaranan
    şəkildir, `expires_in` saniyədən sonra kod dəyişir."""

    code: str
    url: str
    svg: str
    expires_in: int


class LessonAttendanceRow(BaseModel):
    user_id: int
    display_name: str
    present: bool
    method: str | None = None
    joined_at: str | None = None


class LessonVideoAccess(BaseModel):
    """LiveKit otağına giriş (gün 2). `token` qısaömürlüdür."""

    url: str
    token: str
    room: str
    identity: str
    is_host: bool


class LessonNote(BaseModel):
    """Tələbənin dərs üçün şəxsi qeydi (gün 5). Yalnız özü görür."""

    text: str = Field(default="", max_length=20_000)
    updated_at: str | None = None


class LessonCabinetSummary(BaseModel):
    id: int
    title: str


class LessonCabinet(BaseModel):
    """Tələbə kabinetində bir dərsin səhifəsi (gün 5): dərs, dərc olunmuş
    konspekt, bu dərsin bankından verilmiş tapşırıqlar, şəxsi qeyd."""

    lesson: LessonInfo
    summary: LessonCabinetSummary | None = None
    assignments: list[MyAssignmentInfo] = []
    note: LessonNote


class LessonTranscriptSegment(BaseModel):
    """Bir səs hissəsi (gün 3, ~5 dəqiqə) və ya lövhə şəkli (gün 7)."""

    seq: int
    kind: Literal["audio", "board"] = "audio"
    status: Literal["processing", "ready", "failed"]
    error: str | None = None


class LessonTranscript(BaseModel):
    lesson_id: int
    segments: list[LessonTranscriptSegment]
    text: str


class LessonQuizCreate(BaseModel):
    """Dərs mətnindən sual bankı + xülasə (gün 4)."""

    subject: str
    question_count: int = Field(default=10, ge=3, le=30)
    make_summary: bool = True


# ---- Açıq suallar (Faza 1 «Müəllim AI asistenti», 2026-11-03) ------------


class OpenRubricItem(BaseModel):
    criterion: str = Field(min_length=1, max_length=300)
    points: int = Field(ge=1, le=5)


class OpenQuestionOut(BaseModel):
    id: int
    question_set_id: int
    kind: Literal["qisa", "esse"]
    question: str
    model_answer: str
    rubric: list[OpenRubricItem]
    max_points: int
    difficulty: Difficulty | None = None


class OpenQuestionsOut(BaseModel):
    """Bankın açıq sualları + son generasiyanın vəziyyəti.
    `status`: none | processing | ready | failed. Suallar yığılır: uğursuz
    generasiya əvvəlki sualları silmir."""

    status: str
    error: str | None = None
    items: list[OpenQuestionOut] = []


class GenerateOpenQuestionsRequest(BaseModel):
    count: int = Field(default=5, ge=1, le=15)
    kind: Literal["qarisiq", "qisa", "esse"] = "qarisiq"


class UpdateOpenQuestionRequest(BaseModel):
    kind: Literal["qisa", "esse"]
    question: str = Field(min_length=5, max_length=1000)
    model_answer: str = Field(min_length=1, max_length=3000)
    rubric: list[OpenRubricItem] = Field(min_length=1, max_length=6)
    difficulty: Difficulty | None = None


# ---- Açıq cavabın AI yoxlaması (Faza 1, PR 2) -----------------------------


class OpenCriterionGrade(BaseModel):
    criterion: str
    points: int
    awarded: int
    comment: str = ""


class OpenAnswerOut(BaseModel):
    """Tələbənin açıq cavabı. `status`: grading | graded | failed | confirmed.
    `final_points` yalnız müəllim təsdiqləyəndən sonra var; o vaxta qədər
    `ai_points` TƏKLİFDİR. `model_answer` cavab yoxlanandan sonra göstərilir."""

    id: int
    open_question_id: int
    question: str
    answer: str
    status: str
    max_points: int
    ai_points: int | None = None
    criteria: list[OpenCriterionGrade] = []
    feedback: str | None = None
    final_points: int | None = None
    teacher_comment: str | None = None
    model_answer: str | None = None


class OpenTaskItem(BaseModel):
    open_question_id: int
    kind: str
    question: str
    max_points: int
    answer: OpenAnswerOut | None = None


class SubmitOpenAnswerRequest(BaseModel):
    open_question_id: int
    answer: str = Field(min_length=1, max_length=5000)


class OpenAnswerReviewRow(OpenAnswerOut):
    student_id: int
    display_name: str
    # LLM-siz verilən 0 bal: «qisa» (çox qısa cavab) və ya «injection».
    flagged: str | None = None
    error: str | None = None


class ConfirmOpenAnswerRequest(BaseModel):
    points: int = Field(ge=0, le=30)
    comment: str = Field(default="", max_length=1000)


# ---- Flashcard-lar (Faza 1, PR 3) ------------------------------------------


class FlashcardOut(BaseModel):
    id: int
    question_set_id: int
    front: str
    back: str
    difficulty: Difficulty | None = None


class FlashcardsOut(BaseModel):
    """Bankın kartları + son generasiyanın vəziyyəti (bax `OpenQuestionsOut`,
    eyni naxış: `status` none|processing|ready|failed, kartlar yığılır).
    Dərc vəziyyəti SummaryInfo ilə eyni naxışdır - ayrı sorğu lazım deyil."""

    status: str
    error: str | None = None
    items: list[FlashcardOut] = []
    chat_id: int | None = None
    chat_name: str | None = None
    published_at: str | None = None


class GenerateFlashcardsRequest(BaseModel):
    count: int = Field(default=10, ge=1, le=30)


class UpdateFlashcardRequest(BaseModel):
    front: str = Field(min_length=1, max_length=500)
    back: str = Field(min_length=1, max_length=1000)
    difficulty: Difficulty | None = None


class PublishFlashcardsRequest(BaseModel):
    chat_id: int


class FlashcardPublicationOut(BaseModel):
    question_set_id: int
    chat_id: int
    published_at: str


class FlashcardDeckOut(BaseModel):
    """Tələbənin «Kartlarım» siyahısındakı bir bank."""

    question_set_id: int
    title: str
    subject: str
    chat_id: int
    chat_name: str | None = None
    due_count: int
    total_count: int


class FlashcardStudyCard(BaseModel):
    """Təkrar ekranında tələbəyə göstərilən kart (müəllim sahələri yoxdur)."""

    id: int
    front: str
    back: str


class FlashcardReviewRequest(BaseModel):
    know: bool


# ---- Səhv Detektivi: həlldə ilk səhv addım (QLoRA + sympy) ------------------


class DiagnoseRequest(BaseModel):
    """Şagirdin həlli: `steps` (hər addım ayrıca) və ya `solution` (hər sətir bir addım).
    «1)», «2.» nömrələri hər ikisində atılır."""

    domain: Literal["riyaziyyat", "mentiq"]
    problem: str = Field(min_length=1, max_length=2000)
    steps: list[str] | None = Field(default=None, max_length=15)
    solution: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def _steps_from_solution(self):
        import re

        if not self.steps and self.solution:
            self.steps = self.solution.splitlines()
        # «1) », «2. » nömrələri həm `solution`-da, həm `steps`-də atılır: model addımları özü
        # nömrələyir, sympy isə «2) = 2/5»-i ifadə kimi oxuya bilmir (brauzerdə tutuldu).
        # Nöqtədən sonra boşluq MƏCBURİDİR: «2.5 + 1» onluq kəsrdir, nömrə deyil.
        self.steps = [re.sub(r"^\d+(?:\)|\.(?=\s))\s*", "", s.strip())[:500] for s in (self.steps or []) if s and s.strip()]
        self.steps = [s for s in self.steps if s]
        if not self.steps:
            raise ValueError("steps və ya solution verilməlidir")
        if len(self.steps) > 15:
            raise ValueError("ən çox 15 addım")
        return self


class DiagnoseStep(BaseModel):
    n: int
    text: str
    status: Literal["ok", "wrong", "after_error"]


class DiagnoseReply(BaseModel):
    # "error_found" | "correct" | "unknown" (heç nə yoxlaya bilmədik - «düzgündür» DEYİL)
    status: Literal["error_found", "correct", "unknown"]
    wrong_step: int | None
    error_type: str | None
    error_name: str | None
    explanation: str
    # İzah haradan: "template" (səhv növünə görə hazır mətn), "model" (yoxlanmış model mətni), "rule"
    explanation_source: Literal["template", "model", "rule"] = "rule"
    steps: list[DiagnoseStep]
    # Qərarı kim verdi: "model" (yalnız model - təklif), "model+sympy", "sympy", "none"
    source: Literal["model", "model+sympy", "sympy", "none"]
    sympy_checked: bool
    agreement: bool | None
    model_error: str | None = None


class DiagnoseErrorType(BaseModel):
    code: str
    name: str
    domain: str
    definition: str
    example: str


class DiagnoseInfo(BaseModel):
    """Səhv növləri (UI üçün) və modelin qoşulub-qoşulmadığı."""

    model_available: bool
    backend: str
    error_types: list[DiagnoseErrorType]


class FollowupRequest(BaseModel):
    """Quizdən sonra səhvlərdən ev tapşırığı (bax `server/followup.py`)."""
    question_count: int = Field(default=10, ge=3, le=30)
    due_days: int = Field(default=3, ge=1, le=14)


class FollowupResult(BaseModel):
    assignment_id: int
    question_set_id: int
    title: str
    question_count: int
    missed_count: int
    due_date: str
