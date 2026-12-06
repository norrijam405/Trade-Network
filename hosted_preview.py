from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import Optional
import secrets
import time
from datetime import datetime, timezone

app = FastAPI(title="Trade Network Hosted Preview R2")

USERS = {
    "jordan": {"password": "TradeDemo123!", "role": "WORKER", "name": "Jordan Carter"},
    "owner": {"password": "TradeDemo123!", "role": "EMPLOYER", "name": "Red River Mechanical"},
    "owner2": {"password": "TradeDemo123!", "role": "EMPLOYER", "name": "Fictional Second Employer"},
    "customer": {"password": "TradeDemo123!", "role": "CUSTOMER", "name": "Demo Customer"},
    "admin": {"password": "TradeDemo123!", "role": "ADMIN", "name": "Demo Administrator"},
}
TOKENS = {}
SESSION_TTL_SECONDS = 7200
OPPORTUNITIES = [
    {"id":"n2","title":"HVAC Trainee","employer":"Red River Mechanical","pay":"Training wage","status":"OPEN NOW","will_train":True,"last_confirmed":"Today","fit":"Best Career Move","location":"Oklahoma City"},
    {"id":"n1","title":"Warehouse Helper","employer":"Red River Mechanical","pay":"$18/hr reported","status":"OPEN NOW","will_train":False,"last_confirmed":"Today","fit":"Fastest Money Move","location":"Oklahoma City"},
]
INTROS = []
CONVERSATIONS = []
MESSAGES = []
MEETINGS = []
CUSTOMER_REQUESTS = []
HELP_REQUESTS = []

def now():
    return datetime.now(timezone.utc).isoformat()

def auth_header(authorization: Optional[str]):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "authentication required")
    token = authorization.split(" ", 1)[1]
    user = TOKENS.get(token)
    if not user:
        raise HTTPException(401, "invalid session")
    expires_at = user.get("expires_at")
    if expires_at is not None and expires_at <= time.time():
        TOKENS.pop(token, None)
        raise HTTPException(401, "session expired")
    return user

def require_role(user, role):
    if user["role"] != role:
        raise HTTPException(403, f"role denied: {role}")

def _worker_next_action(username):
    waiting_help = next((x for x in reversed(HELP_REQUESTS) if x["worker"] == username and x["state"] == "WAITING_ON_WORKER"), None)
    if waiting_help:
        return {
            "code": "RESPOND_TO_HELP_REQUEST",
            "title": "Reply to your support coordinator",
            "detail": "Your support request needs one more detail. Reply below so it can return to the review queue.",
            "stage": "SUPPORT_FOLLOWUP",
        }

    worker_intros = [x for x in INTROS if x["worker"] == username]
    if not worker_intros:
        return {
            "code": "REQUEST_INTRO",
            "title": "Request an introduction",
            "detail": "Pick the opportunity that best matches what you need next.",
            "stage": "DISCOVER",
        }

    accepted = [x for x in worker_intros if x["state"] == "ACCEPTED"]
    if not accepted:
        return {
            "code": "WAIT_FOR_EMPLOYER",
            "title": "Employer review in progress",
            "detail": "Your introduction is waiting on the employer. You do not need to submit it again.",
            "stage": "INTRO_PENDING",
        }

    conv_ids = {c["id"] for c in CONVERSATIONS if c["worker"] == username}
    worker_meetings = [m for m in MEETINGS if m["conversation_id"] in conv_ids]
    proposed = [m for m in worker_meetings if m["state"] == "PROPOSED"]
    if proposed:
        return {
            "code": "ACCEPT_INTERVIEW",
            "title": "Accept your interview",
            "detail": f"{proposed[0]['start_at']} is waiting for your confirmation.",
            "stage": "MEETING_PROPOSED",
        }

    confirmed = [m for m in worker_meetings if m["state"] == "CONFIRMED"]
    if confirmed:
        meeting = confirmed[0]
        outcome = meeting.get("employer_outcome")
        response = meeting.get("worker_outcome_response")
        if outcome:
            if response and response.get("response") == "DISPUTE":
                return {
                    "code": "OUTCOME_DISPUTED",
                    "title": "Your interview outcome is disputed",
                    "detail": "The employer report and your response are both retained. This is not a public label or verified employment record. You can continue the conversation or request support.",
                    "stage": "OUTCOME_REVIEW",
                }
            if not response:
                return {
                    "code": "REVIEW_INTERVIEW_OUTCOME",
                    "title": "Review the employer's interview update",
                    "detail": f"Employer-reported outcome: {outcome['status'].replace('_', ' ').lower()}. You can acknowledge it or dispute it.",
                    "stage": "OUTCOME_REVIEW",
                }
            if outcome["status"] == "NOT_SELECTED":
                return {
                    "code": "NO_DEAD_END_NEXT_STEP",
                    "title": "Keep moving toward your next opportunity",
                    "detail": "The employer reported that you were not selected. That is not a permanent label. Request support or choose another opportunity.",
                    "stage": "NEXT_OPPORTUNITY",
                }
            if outcome["status"] == "OFFER_RECEIVED":
                return {
                    "code": "REVIEW_OFFER_DETAILS",
                    "title": "Review the offer details directly",
                    "detail": "The employer reported an offer. Confirm the terms directly with them; this is not employment verification.",
                    "stage": "OFFER_REVIEW",
                }
            if outcome["status"] == "FOLLOW_UP":
                return {
                    "code": "WAIT_FOR_EMPLOYER_FOLLOWUP",
                    "title": "Employer follow-up is pending",
                    "detail": "The employer reported that another update is coming. Keep the conversation open.",
                    "stage": "FOLLOWUP_PENDING",
                }
            return {
                "code": "COORDINATE_NEXT_STEP",
                "title": "Coordinate the next interview step",
                "detail": "The employer recorded a scheduling or attendance update. Use the conversation to agree on what happens next.",
                "stage": "INTERVIEW_COORDINATION",
            }
        if meeting.get("employer_completion_report"):
            return {
                "code": "WAIT_FOR_EMPLOYER_OUTCOME",
                "title": "Interview completion reported",
                "detail": "The employer reported that the interview is complete. Their worker-visible outcome update is pending; this is not an employment decision or verification.",
                "stage": "OUTCOME_PENDING",
            }
        return {
            "code": "PREPARE_INTERVIEW",
            "title": "Prepare for your confirmed interview",
            "detail": f"Interview confirmed for {meeting['start_at']}.",
            "stage": "MEETING_CONFIRMED",
        }

    worker_messages = [m for m in MESSAGES if m["conversation_id"] in conv_ids and m["sender"] == username]
    if not worker_messages:
        return {
            "code": "SEND_FIRST_MESSAGE",
            "title": "Send your first message",
            "detail": "Your introduction was accepted. Start the conversation with the employer.",
            "stage": "CONVERSATION_OPEN",
        }

    return {
        "code": "WAIT_FOR_INTERVIEW",
        "title": "Keep the conversation moving",
        "detail": "You have contacted the employer. Watch for an interview proposal or reply.",
        "stage": "CONVERSATION_ACTIVE",
    }

def _employer_next_action(username):
    pending = [x for x in INTROS if x["employer"] == username and x["state"] == "PENDING"]
    if pending:
        return {
            "code": "REVIEW_INTRO",
            "title": "Review a worker introduction",
            "detail": f"{pending[0]['worker_name']} is waiting for your decision.",
            "stage": "INTRO_PENDING",
        }

    conv_ids = {c["id"] for c in CONVERSATIONS if c["employer"] == username}
    if not conv_ids:
        return {
            "code": "WAIT_FOR_INTRO",
            "title": "No worker action needed right now",
            "detail": "New worker introductions will appear here when they are requested.",
            "stage": "IDLE",
        }

    employer_meetings = [m for m in MEETINGS if m["conversation_id"] in conv_ids]
    if any(m["state"] == "CONFIRMED" for m in employer_meetings):
        m = next(m for m in employer_meetings if m["state"] == "CONFIRMED")
        worker_response = m.get("worker_outcome_response")
        if worker_response and worker_response.get("response") == "DISPUTE":
            return {
                "code": "REVIEW_WORKER_OUTCOME_DISPUTE",
                "title": "Review the worker's response",
                "detail": "The worker disputes the interview report. Keep the exchange private and preserve both statements; do not treat either as a public rating.",
                "stage": "OUTCOME_REVIEW",
            }
        if m.get("employer_outcome"):
            return {
                "code": "WAIT_FOR_WORKER_OUTCOME_RESPONSE",
                "title": "Interview update recorded",
                "detail": "The worker can acknowledge or dispute the employer-reported update. The record does not verify employment or credentials.",
                "stage": "OUTCOME_REVIEW",
            }
        if m.get("employer_completion_report"):
            return {
                "code": "RECORD_INTERVIEW_OUTCOME",
                "title": "Record the interview outcome",
                "detail": "You reported that the interview is complete. Record the worker-visible next step; this remains an employer-reported statement, not independent verification.",
                "stage": "OUTCOME_PENDING",
            }
        return {
            "code": "PREPARE_INTERVIEW",
            "title": "Prepare for the confirmed interview",
            "detail": f"Interview confirmed for {m['start_at']}. Mark it complete after it takes place.",
            "stage": "MEETING_CONFIRMED",
        }

    if any(m["state"] == "PROPOSED" for m in employer_meetings):
        return {
            "code": "WAIT_FOR_WORKER_CONFIRMATION",
            "title": "Interview proposal sent",
            "detail": "The worker still needs to accept the interview time.",
            "stage": "MEETING_PROPOSED",
        }

    employer_messages = [m for m in MESSAGES if m["conversation_id"] in conv_ids and m["sender"] == username]
    if not employer_messages:
        return {
            "code": "SEND_FIRST_MESSAGE",
            "title": "Message the worker",
            "detail": "The introduction is accepted. Start the conversation before proposing an interview.",
            "stage": "CONVERSATION_OPEN",
        }

    return {
        "code": "PROPOSE_INTERVIEW",
        "title": "Propose an interview",
        "detail": "The conversation is active. Move the worker to a real next step.",
        "stage": "CONVERSATION_ACTIVE",
    }

@app.get("/api/next-action")
def next_action(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    if u["role"] == "WORKER":
        return _worker_next_action(u["username"])
    if u["role"] == "EMPLOYER":
        return _employer_next_action(u["username"])
    raise HTTPException(403, "next action not available for role")

def _worker_journey_receipt(username):
    next_state = _worker_next_action(username)
    worker_intros = [x for x in INTROS if x["worker"] == username]
    conv_ids = {c["id"] for c in CONVERSATIONS if c["worker"] == username}
    worker_messages = [m for m in MESSAGES if m["conversation_id"] in conv_ids and m["sender"] == username]
    worker_meetings = [m for m in MEETINGS if m["conversation_id"] in conv_ids]

    events = []
    for intro in worker_intros:
        events.append({
            "event_type": "INTRO_REQUESTED",
            "state": intro["state"],
            "reference": intro["id"],
            "recorded_at": intro.get("created_at"),
            "truth_state": "SUPPORTED",
        })
        if intro["state"] == "ACCEPTED":
            events.append({
                "event_type": "INTRO_ACCEPTED",
                "state": "ACCEPTED",
                "reference": intro["id"],
                "recorded_at": intro.get("created_at"),
                "truth_state": "SUPPORTED",
            })

    for message in worker_messages:
        events.append({
            "event_type": "WORKER_MESSAGE_SENT",
            "state": "RECORDED",
            "reference": message["id"],
            "recorded_at": message.get("created_at"),
            "truth_state": "SUPPORTED",
        })

    for meeting in worker_meetings:
        events.append({
            "event_type": "INTERVIEW_" + meeting["state"],
            "state": meeting["state"],
            "reference": meeting["id"],
            "recorded_at": meeting.get("start_at"),
            "truth_state": "SUPPORTED",
        })

    return {
        "receipt_type": "CAREER_JOURNEY_ACTIVITY",
        "worker_id": username,
        "generated_at": now(),
        "current_stage": next_state["stage"],
        "next_action_code": next_state["code"],
        "events": events,
        "evidence_scope": "PLATFORM_RECORDED_ACTIVITY_ONLY",
        "authority_state": "UNKNOWN",
        "qualifying_hours_authority": "NONE",
        "credential_acceptance_authority": "NONE",
        "disclaimer": "This receipt records fictional pilot activity inside Trade Network. It is not a credential, license, qualifying-hours decision, employment verification, or regulator acceptance.",
    }

@app.get("/api/worker/journey-receipt")
def worker_journey_receipt(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "WORKER")
    return _worker_journey_receipt(u["username"])

class LoginBody(BaseModel):
    identifier: str
    password: str

class IntroBody(BaseModel):
    opportunity_id: str

class MessageBody(BaseModel):
    body: str

class MeetingBody(BaseModel):
    conversation_id: str
    start_at: str = "Tomorrow 10:00 AM"
    end_at: str = "Tomorrow 10:30 AM"

class MeetingOutcomeBody(BaseModel):
    status: str
    note: str = ""

class MeetingOutcomeResponseBody(BaseModel):
    response: str
    note: str = ""

MEETING_OUTCOMES = {
    "OFFER_RECEIVED", "NOT_SELECTED", "FOLLOW_UP",
    "RESCHEDULE_REQUESTED", "CANCELLED", "NO_SHOW",
}
MEETING_OUTCOME_RESPONSES = {"ACKNOWLEDGE", "DISPUTE"}
MEETING_NON_OCCURRENCE_OUTCOMES = {"RESCHEDULE_REQUESTED", "CANCELLED", "NO_SHOW"}

class CustomerBody(BaseModel):
    service_category: str = "HVAC"
    description: str = ""
    location_text: str = "Oklahoma City"
    urgency: str = "THIS_WEEK"
    learner_preference: str = "NO_PREFERENCE"

class WorkerHelpBody(BaseModel):
    blocker: str
    details: str = ""
    urgency: str = "THIS_WEEK"

class WorkerHelpReviewBody(BaseModel):
    state: str
    worker_visible_update: str = ""
    resource_ids: list[str] = []

class WorkerHelpResponseBody(BaseModel):
    message: str

class WorkerResourceFollowupBody(BaseModel):
    resource_id: str
    outcome: str
    details: str = ""

@app.get("/health")
def health():
    return {"ok": True, "service":"trade-network-r2-preview"}

@app.post("/api/login")
def login(body: LoginBody):
    key = body.identifier.strip().lower()
    u = USERS.get(key)
    if not u or body.password != u["password"]:
        raise HTTPException(401, "invalid credentials")
    token = secrets.token_urlsafe(24)
    expires_at = time.time() + SESSION_TTL_SECONDS
    TOKENS[token] = {"username":key, **u, "expires_at":expires_at}
    return {"session_token":token,"user_id":key,"roles":[u["role"]],"name":u["name"],"expires_in":SESSION_TTL_SECONDS}

@app.post("/api/logout")
def logout(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    token = authorization.split(" ", 1)[1]
    TOKENS.pop(token, None)
    return {"ok": True, "user_id": u["username"]}

@app.get("/api/me")
def me(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    return {"user_id":u["username"],"roles":[u["role"]],"name":u["name"]}

@app.get("/api/opportunities")
def opportunities(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "WORKER")
    return {"items":OPPORTUNITIES,"truth_state":"DEMO"}

@app.post("/api/intros")
def create_intro(body: IntroBody, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "WORKER")
    opp = next((x for x in OPPORTUNITIES if x["id"] == body.opportunity_id), None)
    if not opp:
        raise HTTPException(404, "opportunity not found")
    existing = next((x for x in INTROS if x["worker"]==u["username"] and x["opportunity_id"]==body.opportunity_id and x["state"] in ("PENDING","ACCEPTED")), None)
    if existing:
        return existing
    item = {"id":f"intro-{len(INTROS)+1}","worker":u["username"],"worker_name":u["name"],"opportunity_id":opp["id"],"opportunity_title":opp["title"],"employer":"owner","state":"PENDING","created_at":now()}
    INTROS.append(item)
    return item

@app.get("/api/partner/intros")
def partner_intros(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "EMPLOYER")
    return {"items":[x for x in INTROS if x["employer"]==u["username"]]}

@app.post("/api/partner/intros/{intro_id}/accept")
def accept_intro(intro_id: str, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "EMPLOYER")
    intro = next((x for x in INTROS if x["id"]==intro_id and x["employer"]==u["username"]), None)
    if not intro:
        raise HTTPException(404, "intro not found")
    intro["state"] = "ACCEPTED"
    conv = next((c for c in CONVERSATIONS if c["intro_id"]==intro_id), None)
    if not conv:
        conv = {"id":f"conv-{len(CONVERSATIONS)+1}","intro_id":intro_id,"worker":intro["worker"],"employer":u["username"],"state":"OPEN"}
        CONVERSATIONS.append(conv)
    return {"intro":intro,"conversation":conv}

@app.get("/api/conversations")
def conversations(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    items = [c for c in CONVERSATIONS if u["username"] in (c["worker"],c["employer"])]
    return {"items":items}

@app.get("/api/conversations/{conversation_id}/messages")
def get_messages(conversation_id: str, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    c = next((x for x in CONVERSATIONS if x["id"]==conversation_id), None)
    if not c or u["username"] not in (c["worker"],c["employer"]):
        raise HTTPException(403, "conversation access denied")
    return {"items":[m for m in MESSAGES if m["conversation_id"]==conversation_id]}

@app.post("/api/conversations/{conversation_id}/messages")
def send_message(conversation_id: str, body: MessageBody, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    clean_body = body.body.strip()
    if not clean_body:
        raise HTTPException(422, "message body required")
    c = next((x for x in CONVERSATIONS if x["id"]==conversation_id), None)
    if not c or u["username"] not in (c["worker"],c["employer"]):
        raise HTTPException(403, "conversation access denied")
    m = {"id":f"msg-{len(MESSAGES)+1}","conversation_id":conversation_id,"sender":u["username"],"sender_name":u["name"],"body":clean_body,"created_at":now()}
    MESSAGES.append(m)
    return m

@app.post("/api/meetings")
def create_meeting(body: MeetingBody, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    c = next((x for x in CONVERSATIONS if x["id"]==body.conversation_id), None)
    if not c or u["username"] not in (c["worker"],c["employer"]):
        raise HTTPException(403, "conversation access denied")
    existing = next((m for m in MEETINGS
                     if m["conversation_id"] == c["id"]
                     and m["start_at"] == body.start_at
                     and m["end_at"] == body.end_at
                     and m["state"] in ("PROPOSED", "CONFIRMED")), None)
    if existing:
        return existing
    mt = {"id":f"meet-{len(MEETINGS)+1}","conversation_id":c["id"],"start_at":body.start_at,"end_at":body.end_at,"state":"PROPOSED","created_by":u["username"],"accepted_by":[]}
    MEETINGS.append(mt)
    return mt

@app.get("/api/meetings")
def list_meetings(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    conv_ids = {c["id"] for c in CONVERSATIONS if u["username"] in (c["worker"],c["employer"])}
    return {"items":[m for m in MEETINGS if m["conversation_id"] in conv_ids]}

@app.post("/api/meetings/{meeting_id}/accept")
def accept_meeting(meeting_id: str, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    m = next((x for x in MEETINGS if x["id"]==meeting_id), None)
    if not m:
        raise HTTPException(404, "meeting not found")
    c = next((x for x in CONVERSATIONS if x["id"]==m["conversation_id"]), None)
    if not c or u["username"] not in (c["worker"],c["employer"]):
        raise HTTPException(403, "meeting access denied")
    if u["username"] not in m["accepted_by"]:
        m["accepted_by"].append(u["username"])
    participants = {c["worker"],c["employer"]}
    if participants.issubset(set(m["accepted_by"] + [m["created_by"]])):
        m["state"] = "CONFIRMED"
    return m

@app.post("/api/partner/meetings/{meeting_id}/completion-report")
def record_meeting_completion_report(meeting_id: str, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "EMPLOYER")
    meeting = next((x for x in MEETINGS if x["id"] == meeting_id), None)
    if not meeting:
        raise HTTPException(404, "meeting not found")
    conversation = next((x for x in CONVERSATIONS if x["id"] == meeting["conversation_id"]), None)
    if not conversation or conversation["employer"] != u["username"]:
        raise HTTPException(403, "meeting access denied")
    if meeting["state"] != "CONFIRMED":
        raise HTTPException(409, "interview must be confirmed before reporting completion")
    if meeting.get("employer_completion_report"):
        return meeting
    if meeting.get("employer_outcome"):
        raise HTTPException(409, "an interview outcome is already recorded")
    meeting["employer_completion_report"] = {
        "reported_by": u["username"],
        "recorded_at": now(),
        "truth_state": "EMPLOYER_CONFIRMED",
        "authority_state": "NONE",
    }
    return meeting


@app.post("/api/partner/meetings/{meeting_id}/outcome")
def record_meeting_outcome(meeting_id: str, body: MeetingOutcomeBody, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "EMPLOYER")
    meeting = next((x for x in MEETINGS if x["id"] == meeting_id), None)
    if not meeting:
        raise HTTPException(404, "meeting not found")
    conversation = next((x for x in CONVERSATIONS if x["id"] == meeting["conversation_id"]), None)
    if not conversation or conversation["employer"] != u["username"]:
        raise HTTPException(403, "meeting access denied")
    if meeting["state"] != "CONFIRMED":
        raise HTTPException(409, "interview must be confirmed before recording an outcome")
    status = body.status.strip().upper()
    note = body.note.strip()
    if status not in MEETING_OUTCOMES:
        raise HTTPException(422, "unsupported interview outcome")
    if meeting.get("employer_completion_report") and status in MEETING_NON_OCCURRENCE_OUTCOMES:
        raise HTTPException(409, "interview completion was already reported; a non-occurrence outcome cannot be added")
    if not meeting.get("employer_completion_report") and status not in MEETING_NON_OCCURRENCE_OUTCOMES:
        raise HTTPException(409, "employer must report interview completion before recording an interview result")
    if meeting.get("employer_outcome"):
        raise HTTPException(409, "an employer outcome is already recorded")
    if len(note) > 500:
        raise HTTPException(422, "outcome note must be 500 characters or fewer")
    recorded_at = now()
    meeting["employer_outcome"] = {
        "status": status,
        "note": note,
        "reported_by": u["username"],
        "recorded_at": recorded_at,
        "truth_state": "EMPLOYER_CONFIRMED",
        "authority_state": "NONE",
    }
    meeting["outcome_truth_state"] = "EMPLOYER_CONFIRMED"
    meeting["outcome_authority"] = "NONE"
    return meeting

@app.post("/api/worker/meetings/{meeting_id}/outcome-response")
def respond_to_meeting_outcome(meeting_id: str, body: MeetingOutcomeResponseBody, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "WORKER")
    meeting = next((x for x in MEETINGS if x["id"] == meeting_id), None)
    if not meeting:
        raise HTTPException(404, "meeting not found")
    conversation = next((x for x in CONVERSATIONS if x["id"] == meeting["conversation_id"]), None)
    if not conversation or conversation["worker"] != u["username"]:
        raise HTTPException(403, "meeting access denied")
    if not meeting.get("employer_outcome"):
        raise HTTPException(409, "no employer outcome is available to respond to")
    if meeting.get("worker_outcome_response"):
        raise HTTPException(409, "a worker response is already recorded")
    response = body.response.strip().upper()
    note = body.note.strip()
    if response not in MEETING_OUTCOME_RESPONSES:
        raise HTTPException(422, "response must be ACKNOWLEDGE or DISPUTE")
    if len(note) > 500:
        raise HTTPException(422, "response note must be 500 characters or fewer")
    meeting["worker_outcome_response"] = {
        "response": response,
        "note": note,
        "responded_by": u["username"],
        "responded_at": now(),
        "truth_state": "SUPPORTED",
    }
    meeting["outcome_truth_state"] = "DISPUTED" if response == "DISPUTE" else "EMPLOYER_CONFIRMED"
    meeting["outcome_authority"] = "NONE"
    return meeting

@app.post("/api/customer/requests")
def customer_request(body: CustomerBody, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "CUSTOMER")
    existing = next((x for x in CUSTOMER_REQUESTS
                     if x["customer"] == u["username"]
                     and x["service_category"] == body.service_category
                     and x["description"] == body.description
                     and x["location_text"] == body.location_text
                     and x["urgency"] == body.urgency
                     and x["learner_preference"] == body.learner_preference
                     and x["state"] == "MATCHED"), None)
    if existing:
        return existing
    item = {"id":f"req-{len(CUSTOMER_REQUESTS)+1}","customer":u["username"],**body.model_dump(),"state":"MATCHED","matched_business":"Red River Mechanical","truth_state":"DEMO","created_at":now()}
    CUSTOMER_REQUESTS.append(item)
    return item

HELP_BLOCKERS = {
    "TRANSPORT", "CHILDCARE", "TOOLS", "LICENSING",
    "SCHEDULE", "LOCATION", "TRAINING", "EMPLOYER_RESPONSE", "OTHER",
}
HELP_URGENCIES = {"IMMEDIATELY", "THIS_WEEK", "EXPLORING"}

SUPPORT_RESOURCES = [
    {
        "id": "okc_workforce_hope_center",
        "name": "Workforce Community Hope Center",
        "blockers": ["TRAINING", "EMPLOYER_RESPONSE", "CHILDCARE", "OTHER"],
        "summary": "Free job-seeker navigation. A Hope Navigator can help locate jobs, build a resume, find training programs, and connect people to benefit and community partners.",
        "eligibility": "For Oklahomans seeking jobs. Walk-ins are listed as welcome. Onsite partner services have their own eligibility rules.",
        "contact": "Walk in Monday-Friday, 9 a.m.-5 p.m. The state source page does not list a direct phone number.",
        "address": "7201 NW 10th St, Oklahoma City, OK 73127, USA",
        "website": "https://oklahoma.gov/okdhs/contact-us/workforce.html",
        "source_url": "https://oklahoma.gov/okdhs/contact-us/workforce.html",
        "source_checked_at": "2026-12-05",
        "source_status": "OFFICIAL_SOURCE_CHECKED",
        "availability_state": "NOT_CONFIRMED",
        "contact_status": "NOT_CONTACTED_BY_TRADE_NETWORK",
    },
    {
        "id": "ok_snap_works_oic_oklahoma_county",
        "name": "OK SNAP Works - Opportunities Industrialization Center",
        "blockers": ["TRANSPORT", "CHILDCARE", "TOOLS", "LICENSING", "TRAINING"],
        "summary": "OK SNAP Works offers free employment and training services. Eligible participants may also qualify for help with child care, transportation, course supplies, work clothing, tools or safety gear, and exam or license fees.",
        "eligibility": "Requires SNAP benefits, U.S. citizenship or legal-alien status, no qualifying TANF/Ticket to Work cash assistance, adult status on a SNAP case or age 16+ and listed as case payee, ability to work, readiness to start immediately, and residency requirements. Supportive services are conditional and not guaranteed.",
        "contact": "Call (405) 235-2651 and ask about OK SNAP Works participation and current supportive-service availability.",
        "address": "3033 N Walnut Ave, Building East, Oklahoma City, OK 73105, USA",
        "website": "https://oklahoma.gov/okdhs/oksnapworks.html",
        "source_url": "https://oklahoma.gov/okdhs/oksnapworks.html",
        "source_checked_at": "2026-12-05",
        "source_status": "OFFICIAL_SOURCE_CHECKED",
        "availability_state": "NOT_CONFIRMED",
        "contact_status": "NOT_CONTACTED_BY_TRADE_NETWORK",
    },
    {
        "id": "okdhs_child_care_subsidy",
        "name": "Oklahoma Human Services Child Care Subsidy",
        "blockers": ["CHILDCARE"],
        "summary": "Income- and household-size-based assistance that can help pay for licensed child care while a parent works, trains, or attends education. Payments go to participating providers.",
        "eligibility": "Income and household-size rules apply. The provider must participate and choose to accept subsidy payments. A family copayment may apply; approval and a placement are not guaranteed.",
        "contact": "Call (405) 521-3431, email childcaresubsidy@okdhs.org, or apply at https://www.okdhslive.org/.",
        "address": "P.O. Box 25352, Oklahoma City, OK 73125, USA",
        "website": "https://www.okdhslive.org/",
        "source_url": "https://oklahoma.gov/okdhs/services/adult/ccsubsidy/child-care-subsidy.html",
        "source_checked_at": "2026-12-05",
        "source_status": "OFFICIAL_SOURCE_CHECKED",
        "availability_state": "NOT_CONFIRMED",
        "contact_status": "NOT_CONTACTED_BY_TRADE_NETWORK",
    },
    {
        "id": "ok_child_care_resource_referral",
        "name": "Oklahoma Child Care Resource and Referral",
        "blockers": ["CHILDCARE"],
        "summary": "State-administered community referral network that helps Oklahoma families locate child care and understand quality and availability options.",
        "eligibility": "Oklahoma families can request referral help. Individual provider openings, costs, and acceptance of subsidy must be confirmed directly.",
        "contact": "Call (405) 942-5001 or 1-888-962-2772; email contact@okschoolreadiness.org.",
        "address": "2915 N Classen Blvd, Suite 400, Oklahoma City, OK 73106, USA",
        "website": "https://www.okschoolreadiness.org/child-care-resource-referral",
        "source_url": "https://oklahoma.gov/okdhs/services/child-care-services/partners-public/ok-resource-referral.html",
        "source_checked_at": "2026-12-05",
        "source_status": "OFFICIAL_SOURCE_CHECKED",
        "availability_state": "NOT_CONFIRMED",
        "contact_status": "NOT_CONTACTED_BY_TRADE_NETWORK",
    },
    {
        "id": "upward_transitions_local_travel",
        "name": "Upward Transitions - Local Travel Assistance",
        "blockers": ["TRANSPORT", "LOCATION"],
        "summary": "Limited local bus-pass or gas-card assistance may be available for job search, social-service appointments, or travel to a new job until the first paycheck.",
        "eligibility": "Current clients with case-manager contact in the past 90 days may qualify. New clients generally need homelessness with no or limited income, written verification, and a partner-agency email referral. Proof of appointment or employment is required. Gas assistance requires a valid driver license and insurance. Annual limits apply.",
        "contact": "Call (405) 232-5507 before relying on assistance. New-client access requires a partner-agency referral; current clients should contact their case manager.",
        "address": "1134 W Main St, Oklahoma City, OK 73106, USA",
        "website": "https://upwardtransitions.org/emergency-travel/",
        "source_url": "https://upwardtransitions.org/emergency-travel/",
        "source_checked_at": "2026-12-05",
        "source_status": "OFFICIAL_SOURCE_CHECKED",
        "availability_state": "NOT_CONFIRMED",
        "contact_status": "NOT_CONTACTED_BY_TRADE_NETWORK",
    },
    {
        "id": "oklahoma_works_training_etpl",
        "name": "Oklahoma Works - Training and Eligible Training Provider List",
        "blockers": ["TRAINING", "LICENSING"],
        "summary": "State information for WIOA-supported training, approved training providers, registered apprenticeships, and on-the-job training pathways.",
        "eligibility": "WIOA funding is only for eligible individuals and approved programs. A provider listing does not guarantee an individual referral or funding.",
        "contact": "Visit the nearest Oklahoma Works office and ask about WIOA eligibility, the current Eligible Training Provider List, and apprenticeship options.",
        "address": "Statewide Oklahoma program; use the official office locator for the nearest location.",
        "website": "https://oklahoma.gov/workforce/job-seekers/training.html",
        "source_url": "https://oklahoma.gov/workforce/job-seekers/training.html",
        "source_checked_at": "2026-12-05",
        "source_status": "OFFICIAL_SOURCE_CHECKED",
        "availability_state": "NOT_CONFIRMED",
        "contact_status": "NOT_CONTACTED_BY_TRADE_NETWORK",
    },
    {
        "id": "metro_tech_empower",
        "name": "Metro Tech EMPOWER",
        "blockers": ["TRAINING", "LICENSING"],
        "summary": "Career counseling, training and education support, job readiness and placement, and ongoing mentorship. Tuition or financial support may be available for eligible participants through an Oklahoma Human Services grant.",
        "eligibility": "Program eligibility and any grant-funded assistance must be confirmed with Metro Tech. Financial support is not guaranteed.",
        "contact": "Springlake Campus: (405) 424-8324. Ask Metro Tech about EMPOWER eligibility and available support.",
        "address": "1900 Springlake Dr, Oklahoma City, OK 73111, USA",
        "website": "https://www.metrotech.edu/programs-classes/empower",
        "source_url": "https://www.metrotech.edu/programs-classes/empower",
        "source_checked_at": "2026-12-05",
        "source_status": "OFFICIAL_SOURCE_CHECKED",
        "availability_state": "NOT_CONFIRMED",
        "contact_status": "NOT_CONTACTED_BY_TRADE_NETWORK",
    },
]

RESOURCE_FOLLOWUP_TRIAGE = {
    "RECEIVED_HELP": {
        "priority": "FOLLOW_UP",
        "next_step": "Ask the worker whether the original blocker is actually cleared. Do not close the request based on reported help receipt alone.",
    },
    "NO_HELP_AVAILABLE": {
        "priority": "HIGH",
        "next_step": "Review alternative blocker-matched resources. Refresh official source details before sharing another option.",
    },
    "NOT_ELIGIBLE": {
        "priority": "HIGH",
        "next_step": "Review alternative resources and their published eligibility information. Do not infer or override the provider's eligibility decision.",
    },
    "UNABLE_TO_REACH": {
        "priority": "NORMAL",
        "next_step": "Check the official contact route and published contact hours, or consider another source-checked option.",
    },
    "REFERRED_ELSEWHERE": {
        "priority": "HIGH",
        "next_step": "Ask the worker for the referred organization and destination details, then verify its official source before sharing it.",
    },
    "NOT_CONTACTED_YET": {
        "priority": "NORMAL",
        "next_step": "Ask whether the worker needs help preparing to contact the resource or would prefer a later check-in. No unsuccessful contact has been reported.",
    },
    "NEED_MORE_SUPPORT": {
        "priority": "URGENT",
        "next_step": "Prioritize human follow-up: clarify the remaining blocker with the worker and identify a practical alternative next step.",
    },
}


def _help_request_with_resources(item, include_coordinator_triage=False):
    resource_lookup = {resource["id"]: resource for resource in SUPPORT_RESOURCES}
    shared = []
    for receipt in item.get("shared_resources", []):
        resource = resource_lookup.get(receipt.get("resource_id"))
        if resource:
            shared.append({**resource, **receipt})
    followups = []
    for receipt in item.get("resource_followups", []):
        resource = resource_lookup.get(receipt.get("resource_id"))
        enriched = {
            **receipt,
            "resource_name": resource["name"] if resource else receipt.get("resource_id", "Unknown resource"),
        }
        if include_coordinator_triage:
            triage = RESOURCE_FOLLOWUP_TRIAGE.get(receipt.get("outcome"), {
                "priority": "REVIEW",
                "next_step": "Review the worker report and determine the next step manually. No automated action has been taken.",
            })
            enriched["coordinator_triage"] = {
                **triage,
                "human_review_required": True,
            }
        followups.append(enriched)
    return {**item, "shared_resources": shared, "resource_followups": followups}
    resource_lookup = {resource["id"]: resource for resource in SUPPORT_RESOURCES}
    shared = []
    for receipt in item.get("shared_resources", []):
        resource = resource_lookup.get(receipt.get("resource_id"))
        if resource:
            shared.append({**resource, **receipt})
    followups = []
    for receipt in item.get("resource_followups", []):
        resource = resource_lookup.get(receipt.get("resource_id"))
        followups.append({
            **receipt,
            "resource_name": resource["name"] if resource else receipt.get("resource_id", "Unknown resource"),
        })
    return {**item, "shared_resources": shared, "resource_followups": followups}


@app.post("/api/worker/help-requests")
def create_worker_help_request(body: WorkerHelpBody, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "WORKER")
    blocker = body.blocker.strip().upper()
    details = body.details.strip()
    urgency = body.urgency.strip().upper()
    if blocker not in HELP_BLOCKERS:
        raise HTTPException(422, "unsupported blocker category")
    if urgency not in HELP_URGENCIES:
        raise HTTPException(422, "unsupported urgency")
    if len(details) > 1000:
        raise HTTPException(422, "details must be 1000 characters or fewer")
    existing = next((
        x for x in HELP_REQUESTS
        if x["worker"] == u["username"]
        and x["blocker"] == blocker
        and x["details"] == details
        and x["urgency"] == urgency
        and x["state"] in ("OPEN", "IN_REVIEW", "WAITING_ON_WORKER")
    ), None)
    if existing:
        return existing
    item = {
        "id": f"help-{len(HELP_REQUESTS) + 1}",
        "worker": u["username"],
        "worker_name": u["name"],
        "blocker": blocker,
        "details": details,
        "urgency": urgency,
        "state": "OPEN",
        "created_at": now(),
        "truth_state": "SUPPORTED",
        "evidence_scope": "PLATFORM_RECORDED_REQUEST_ONLY",
        "resolution_authority": "NONE",
        "notice": "Request recorded only. No resource, employer, or service provider has been confirmed or contacted.",
    }
    HELP_REQUESTS.append(item)
    return item

@app.get("/api/worker/help-requests")
def list_worker_help_requests(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "WORKER")
    return {"items": [_help_request_with_resources(x) for x in HELP_REQUESTS if x["worker"] == u["username"]]}

@app.post("/api/worker/help-requests/{request_id}/close")
def close_worker_help_request(request_id: str, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "WORKER")
    item = next((x for x in HELP_REQUESTS if x["id"] == request_id and x["worker"] == u["username"]), None)
    if not item:
        raise HTTPException(404, "help request not found")
    if item["state"] != "CLOSED_BY_WORKER":
        item["state"] = "CLOSED_BY_WORKER"
        item["closed_at"] = now()
        item["updated_at"] = now()
    return item

@app.post("/api/worker/help-requests/{request_id}/respond")
def respond_worker_help_request(request_id: str, body: WorkerHelpResponseBody, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "WORKER")
    item = next((x for x in HELP_REQUESTS if x["id"] == request_id and x["worker"] == u["username"]), None)
    if not item:
        raise HTTPException(404, "help request not found")
    if item["state"] != "WAITING_ON_WORKER":
        raise HTTPException(409, "request is not waiting for a worker response")
    message = body.message.strip()
    if not message or len(message) > 500:
        raise HTTPException(422, "reply must contain 1 to 500 characters")
    responses = item.setdefault("worker_responses", [])
    responses.append({
        "message": message,
        "responded_by": u["username"],
        "responded_at": now(),
        "truth_state": "SUPPORTED",
    })
    item["state"] = "OPEN"
    item["worker_visible_update"] = "Your reply was recorded. The request is back in the review queue."
    item["updated_at"] = now()
    item["last_worker_response_at"] = item["updated_at"]
    item["resolution_authority"] = "NONE"
    return item


@app.post("/api/worker/help-requests/{request_id}/resource-followups")
def submit_worker_resource_followup(request_id: str, body: WorkerResourceFollowupBody, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "WORKER")
    item = next((x for x in HELP_REQUESTS if x["id"] == request_id and x["worker"] == u["username"]), None)
    if not item:
        raise HTTPException(404, "help request not found")
    if item["state"] == "CLOSED_BY_WORKER":
        raise HTTPException(409, "worker-closed request cannot receive a resource follow-up")
    resource_id = body.resource_id.strip()
    shared_resource_ids = {entry.get("resource_id") for entry in item.get("shared_resources", [])}
    if resource_id not in shared_resource_ids:
        raise HTTPException(409, "resource has not been shared on this help request")
    outcome = body.outcome.strip().upper()
    allowed_outcomes = {
        "RECEIVED_HELP",
        "NO_HELP_AVAILABLE",
        "NOT_ELIGIBLE",
        "UNABLE_TO_REACH",
        "REFERRED_ELSEWHERE",
        "NOT_CONTACTED_YET",
        "NEED_MORE_SUPPORT",
    }
    if outcome not in allowed_outcomes:
        raise HTTPException(422, "unsupported resource follow-up outcome")
    details = body.details.strip()
    if len(details) > 500:
        raise HTTPException(422, "resource follow-up details must be 500 characters or fewer")
    followups = item.setdefault("resource_followups", [])
    followup = {
        "id": f"resource-followup-{len(followups) + 1}",
        "resource_id": resource_id,
        "outcome": outcome,
        "details": details,
        "reported_by": u["username"],
        "reported_at": now(),
        "review_state": "SUBMITTED",
        "truth_state": "SUPPORTED",
        "authority_state": "NONE",
    }
    followups.append(followup)
    item["state"] = "OPEN"
    item["worker_visible_update"] = "Your resource update was recorded and sent to the coordinator for review. Trade Network has not independently verified the reported outcome."
    item["updated_at"] = now()
    item["last_resource_followup_at"] = item["updated_at"]
    item["resolution_authority"] = "NONE"
    return _help_request_with_resources(item)


@app.get("/api/admin/help-resources")
def admin_help_resources(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "ADMIN")
    return {"items": SUPPORT_RESOURCES, "truth_state": "OFFICIAL_SOURCE_CHECKED_DIRECTORY_ONLY"}


@app.get("/api/admin/help-requests")
def admin_help_requests(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "ADMIN")
    return {"items": [_help_request_with_resources(x, include_coordinator_triage=True) for x in HELP_REQUESTS], "truth_state": "SUPPORTED_PLATFORM_ACTIVITY_ONLY"}

@app.patch("/api/admin/help-requests/{request_id}")
def review_worker_help_request(request_id: str, body: WorkerHelpReviewBody, authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "ADMIN")
    item = next((x for x in HELP_REQUESTS if x["id"] == request_id), None)
    if not item:
        raise HTTPException(404, "help request not found")
    if item["state"] == "CLOSED_BY_WORKER":
        raise HTTPException(409, "worker-closed request cannot be reopened in this pilot")
    state = body.state.strip().upper()
    if state not in {"OPEN", "IN_REVIEW", "WAITING_ON_WORKER"}:
        raise HTTPException(422, "unsupported review state; this pilot cannot mark a request resolved")
    update = body.worker_visible_update.strip()
    if len(update) > 500:
        raise HTTPException(422, "worker update must be 500 characters or fewer")
    resource_ids = list(dict.fromkeys(body.resource_ids))
    if len(resource_ids) > 3:
        raise HTTPException(422, "at most three resources may be shared at once")
    resource_lookup = {resource["id"]: resource for resource in SUPPORT_RESOURCES}
    for resource_id in resource_ids:
        resource = resource_lookup.get(resource_id)
        if not resource:
            raise HTTPException(422, "unknown support resource")
        if item["blocker"] not in resource["blockers"]:
            raise HTTPException(422, "support resource does not match this blocker")
    if resource_ids and state != "WAITING_ON_WORKER":
        raise HTTPException(422, "resources can only be shared with a worker-visible follow-up")
    if resource_ids and not update:
        update = "A coordinator shared possible resources for your blocker. Contact each organization directly to confirm current eligibility and availability, then tell us what happened."
    if state == "WAITING_ON_WORKER" and not update:
        raise HTTPException(422, "a worker-visible update is required")
    item["state"] = state
    item["reviewed_by"] = u["username"]
    item["worker_visible_update"] = update
    item["updated_at"] = now()
    item["resolution_authority"] = "NONE"
    shared = item.setdefault("shared_resources", [])
    existing_resource_ids = {entry.get("resource_id") for entry in shared}
    for resource_id in resource_ids:
        if resource_id not in existing_resource_ids:
            shared.append({
                "resource_id": resource_id,
                "shared_at": now(),
                "truth_state": "SUPPORTED",
                "availability_state": "NOT_CONFIRMED",
                "contact_status": "NOT_CONTACTED_BY_TRADE_NETWORK",
            })
    for followup in item.setdefault("resource_followups", []):
        if followup.get("review_state") == "SUBMITTED":
            followup["review_state"] = "REVIEWED"
            followup["reviewed_by"] = u["username"]
            followup["reviewed_at"] = now()
    return _help_request_with_resources(item, include_coordinator_triage=True)

@app.get("/api/admin/control-tower")
def control_tower(authorization: Optional[str] = Header(None)):
    u = auth_header(authorization)
    require_role(u, "ADMIN")
    return {
        "decision_state":"UNKNOWN",
        "truth_state":"DEMO",
        "counts":{
            "introductions":len(INTROS),
            "accepted_introductions":len([x for x in INTROS if x["state"]=="ACCEPTED"]),
            "conversations":len(CONVERSATIONS),
            "messages":len(MESSAGES),
            "meetings":len(MEETINGS),
            "confirmed_meetings":len([x for x in MEETINGS if x["state"]=="CONFIRMED"]),
            "customer_requests":len(CUSTOMER_REQUESTS),
            "worker_help_requests":len(HELP_REQUESTS),
            "open_worker_help_requests":len([x for x in HELP_REQUESTS if x["state"] == "OPEN"]),
            "resource_followups_recorded":sum(len(x.get("resource_followups", [])) for x in HELP_REQUESTS),
            "pending_resource_followups":sum(1 for x in HELP_REQUESTS for f in x.get("resource_followups", []) if f.get("review_state") == "SUBMITTED"),
        }
    }

HTML = r"""<!doctype html>
<html>
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Trade Network R2 Preview</title>
<style>
:root{--bg:#f7f5f0;--ink:#1c1917;--panel:#fff;--line:#e7e2d9;--gold:#d49b2a;--green:#2f7d5b;--blue:#2563a6;--red:#b84a4a;--muted:#716b63}
*{box-sizing:border-box}body{margin:0;font-family:Segoe UI,system-ui,sans-serif;background:var(--bg);color:var(--ink);font-size:17px}
header{background:#1c1917;color:#fff;padding:18px 28px;display:flex;align-items:center;gap:14px;position:sticky;top:0;z-index:5}
.logo{width:38px;height:38px;border-radius:10px;background:#2b2825;display:grid;place-items:center;color:#f0b84b;font-weight:800;font-size:21px}
header h1{font-size:21px;margin:0}.tag{color:#cfc8bd;font-size:13px}.wrap{max-width:1180px;margin:auto;padding:28px}
.notice{border:1px solid #ead19b;background:#fff8e8;border-radius:14px;padding:12px 16px;color:#6b4d13;margin-bottom:20px;font-size:14px}
.grid{display:grid;grid-template-columns:260px 1fr;gap:22px}.card{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:20px;box-shadow:0 2px 8px rgba(30,25,20,.04)}
.side button,.btn{width:100%;border:0;border-radius:12px;padding:12px 14px;margin:5px 0;font-weight:650;font-size:15px;cursor:pointer;text-align:left}
.side button{background:#f2eee7;color:#312d28}.side button.active{background:#211e1b;color:#f0b84b}.btn{width:auto;background:#1c1917;color:#fff;text-align:center}.btn.gold{background:#b77b13}.btn.secondary{background:#fff;color:#39342f;border:1px solid #d8d1c7}.btn.green{background:var(--green)}
h2{font-size:30px;margin:0 0 6px}h3{margin:0 0 8px}.muted{color:var(--muted)}.row{display:flex;gap:12px;flex-wrap:wrap}.pill{display:inline-flex;padding:6px 10px;border-radius:999px;background:#f0ece6;font-size:13px;font-weight:700}.pill.green{background:#e7f4ed;color:#256349}.pill.blue{background:#eaf2fb;color:#245e91}.pill.gold{background:#fff3d7;color:#805713}
.item{border:1px solid var(--line);border-radius:15px;padding:16px;margin:12px 0}.item strong{font-size:18px}.split{display:grid;grid-template-columns:1fr 1fr;gap:14px}
input,textarea,select{width:100%;padding:12px 13px;border:1px solid #d9d2c8;border-radius:11px;font:inherit;background:#fff;margin:5px 0 12px}.status{font-size:14px;margin-top:10px;padding:10px;border-radius:10px;background:#f4f0ea}.ok{background:#e9f6ef;color:#225f43}.bad{background:#faecec;color:#8a3030}
.metric{font-size:30px;font-weight:800}.hidden{display:none}@media(max-width:800px){.grid{grid-template-columns:1fr}.side{display:flex;overflow:auto}.side button{min-width:150px}.split{grid-template-columns:1fr}.wrap{padding:16px}h2{font-size:25px}}
</style>
</head>
<body>
<header><div class="logo">T</div><div><h1>Trade Network</h1><div class="tag">Career mobility pilot · hosted R2 preview</div></div></header>
<div class="wrap">
<div class="notice">Prototype preview with fictional demo identities. Visual perspective changes create a new authenticated demo session. Activity shown here is not proof of market success.</div>
<div class="grid">
<div class="side card">
<button onclick="loginAs('jordan')" id="nav-worker">Worker</button>
<button onclick="loginAs('owner')" id="nav-employer">Employer</button>
<button onclick="loginAs('customer')" id="nav-customer">Customer</button>
<button onclick="loginAs('admin')" id="nav-admin">Admin</button>
<div class="status" id="session">Not signed in</div>
</div>
<div>
<section id="worker" class="card hidden">
<h2>Jordan Carter</h2><p class="muted">Aspiring HVAC Technician · Oklahoma City</p>
<div class="row"><span class="pill gold">I need work this week</span><span class="pill green">45% career progress</span></div>
<h3 style="margin-top:22px">What should I do next?</h3><div id="worker-next" class="item"></div>
<h3 style="margin-top:22px">Opportunity Reality</h3><div id="opps"></div>
<h3 style="margin-top:22px">Messages & schedule</h3><div id="worker-conv" class="item muted">No accepted introduction yet.</div>
<div id="worker-meetings"></div>
<h3 style="margin-top:22px">My journey receipt</h3><div id="worker-receipt" class="item muted">Platform-recorded activity will appear here.</div>
<h3 style="margin-top:22px">Still need help? No dead end.</h3>
<p class="muted">Tell us what is blocking your next step. We record the request so it can be reviewed; submitting it does not mean a resource or provider has been found.</p>
<label>What is getting in your way?</label>
<select id="help-blocker">
<option value="TRANSPORT">Transportation</option><option value="CHILDCARE">Childcare</option>
<option value="TOOLS">Tools or equipment</option><option value="LICENSING">Licensing or certification</option>
<option value="SCHEDULE">Schedule or availability</option><option value="LOCATION">Location or distance</option>
<option value="TRAINING">Training or experience</option><option value="EMPLOYER_RESPONSE">Employer has not responded</option>
<option value="OTHER">Something else</option>
</select>
<label>Anything we should understand? (optional)</label>
<textarea id="help-details" rows="3" maxlength="1000" placeholder="Share only what is needed to explain the blocker."></textarea>
<label>How urgent is it?</label>
<select id="help-urgency"><option value="IMMEDIATELY">I need help immediately</option><option value="THIS_WEEK" selected>This week</option><option value="EXPLORING">I am exploring options</option></select>
<button class="btn gold" onclick="submitWorkerHelp()">I still need help</button>
<div id="worker-help-status" class="item muted">No help request submitted.</div>
</section>
<section id="employer" class="card hidden">
<h2>Red River Mechanical</h2><p class="muted">Employer development portal</p>
<div class="row"><span class="pill green">First Opportunity Partner</span><span class="pill blue">Will train</span></div>
<h3 style="margin-top:22px">What should I do next?</h3><div id="employer-next" class="item"></div>
<h3 style="margin-top:22px">Introduction requests</h3><div id="employer-intros"></div>
<h3 style="margin-top:22px">Conversation</h3><div id="employer-conv" class="item muted">Accept an introduction to unlock messaging.</div>
<h3 style="margin-top:22px">Interview outcomes</h3><div id="employer-meetings"></div>
</section>
<section id="customer" class="card hidden">
<h2>I Need Help</h2><p class="muted">Submit a service request and see its truthful status.</p>
<label>Service</label><select id="service"><option>HVAC</option><option>Electrical</option><option>Plumbing</option><option>Home Repair</option></select>
<label>Describe the problem</label><textarea id="desc" rows="3" placeholder="AC is not cooling the upstairs bedrooms"></textarea>
<label>Location</label><input id="loc" value="Oklahoma City">
<button class="btn gold" onclick="submitCustomer()">Find someone to help</button>
<div id="customer-status"></div>
</section>
<section id="admin" class="card hidden">
<h2>Control Tower</h2><p class="muted">Evidence state remains UNKNOWN until evidence supports another decision.</p>
<div class="notice"><strong>Decision state: UNKNOWN</strong> · Activity is not proof of market success.</div>
<div id="metrics" class="split"></div>
<h3 style="margin-top:22px">Worker help queue</h3>
<div class="muted">Requests are platform-recorded and do not imply a resource match or completed intervention.</div>
<div id="admin-help"></div>
</section>
</div></div></div>
<script>
let token=null,role=null,user=null;
function escapeHtml(value){return String(value??"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]));}
async function api(path,opt={}){opt.headers={...(opt.headers||{}),"Content-Type":"application/json"};if(token)opt.headers.Authorization="Bearer "+token;const r=await fetch(path,opt);let b={};try{b=await r.json()}catch{}if(!r.ok)throw new Error(b.detail||("HTTP "+r.status));return b}
function show(id){["worker","employer","customer","admin"].forEach(x=>document.getElementById(x).classList.add("hidden"));document.getElementById(id).classList.remove("hidden");["worker","employer","customer","admin"].forEach(x=>document.getElementById("nav-"+x).classList.remove("active"));document.getElementById("nav-"+id).classList.add("active")}
async function loadWorkerReceipt(){const r=await api("/api/worker/journey-receipt");const box=document.getElementById("worker-receipt");const events=r.events||[];box.className="item";box.innerHTML='<div class="row"><span class="pill blue">'+r.evidence_scope.replaceAll("_"," ")+'</span><span class="pill">Authority '+r.authority_state+'</span></div><strong>'+events.length+' recorded milestone'+(events.length===1?'':'s')+'</strong><div class="muted" style="margin-top:8px">'+(events.length?events.map(e=>e.event_type.replaceAll("_"," ")+' · '+e.state).join("<br>"):'No journey events recorded yet.')+'</div><div class="muted" style="margin-top:10px;font-size:13px">Not a credential, license, qualifying-hours decision, or regulator acceptance.</div>'}
async function loadWorkerHelp(){const b=await api("/api/worker/help-requests");const box=document.getElementById("worker-help-status");if(!b.items.length){box.className="item muted";box.textContent="No help request submitted.";return}box.className="item";box.innerHTML=b.items.slice().reverse().map(x=>'<div><strong>'+escapeHtml(x.blocker.replaceAll("_"," "))+'</strong><div class="muted">'+escapeHtml(x.state)+' · '+escapeHtml(x.urgency.replaceAll("_"," "))+'</div><p>'+escapeHtml(x.details||"No additional details supplied.")+'</p><div class="muted" style="font-size:13px">'+escapeHtml(x.notice)+'</div>'+(x.worker_visible_update?'<div class="status">'+escapeHtml(x.worker_visible_update)+'</div>':'')+(x.worker_responses&&x.worker_responses.length?'<div class="status"><strong>Your replies</strong><br>'+x.worker_responses.map(r=>escapeHtml(r.message)).join("<br>")+'</div>':'')+(x.shared_resources&&x.shared_resources.length?'<div class="status"><strong>Possible resources shared</strong>'+x.shared_resources.map(r=>'<div style="margin-top:10px"><a href="'+escapeHtml(r.website)+'" target="_blank" rel="noopener">'+escapeHtml(r.name)+'</a><div>'+escapeHtml(r.summary)+'</div><div class="muted">Eligibility: '+escapeHtml(r.eligibility)+'</div><div class="muted">Contact: '+escapeHtml(r.contact)+'</div><span class="pill">'+escapeHtml(r.availability_state)+'</span>'+(x.state!=="CLOSED_BY_WORKER"?'<label>What happened when you contacted them?</label><select id="resource-followup-outcome-'+escapeHtml(x.id)+'-'+escapeHtml(r.id)+'"><option value="NOT_CONTACTED_YET">I have not contacted them yet</option><option value="RECEIVED_HELP">I received help</option><option value="NO_HELP_AVAILABLE">No help was available</option><option value="NOT_ELIGIBLE">I was not eligible</option><option value="UNABLE_TO_REACH">I could not reach them</option><option value="REFERRED_ELSEWHERE">They referred me elsewhere</option><option value="NEED_MORE_SUPPORT">I still need help</option></select><input id="resource-followup-note-'+escapeHtml(x.id)+'-'+escapeHtml(r.id)+'" maxlength="500" placeholder="Optional details for the coordinator"><button class="btn" onclick="submitResourceFollowup(\''+escapeHtml(x.id)+'\',\''+escapeHtml(r.id)+'\')">Send update</button>':'')+'</div>').join("")+'<div class="muted" style="margin-top:8px">Your report is shared with the coordinator. Trade Network has not independently verified the outcome or confirmed assistance.</div></div>':'')+(x.resource_followups&&x.resource_followups.length?'<div class="status"><strong>Your resource updates</strong>'+x.resource_followups.map(f=>'<div>'+escapeHtml(f.resource_name)+' · '+escapeHtml(f.outcome.replaceAll("_"," "))+' · '+escapeHtml(f.review_state||"SUBMITTED")+(f.details?'<p>'+escapeHtml(f.details)+'</p>':'')+'</div>').join("")+'</div>':'')+(x.state==="WAITING_ON_WORKER"?'<input id="help-response-'+escapeHtml(x.id)+'" maxlength="500" placeholder="Reply to the coordinator"><button class="btn" onclick="respondWorkerHelp(\''+escapeHtml(x.id)+'\')">Send reply</button>':'')+(x.state!=="CLOSED_BY_WORKER"?'<button class="btn secondary" onclick="closeWorkerHelp(\''+escapeHtml(x.id)+'\')">Close my request</button>':'<span class="pill">Closed by you</span>')+'<span class="pill blue">'+escapeHtml(x.truth_state)+'</span></div>').join("<hr>")}
async function respondWorkerHelp(id){try{const input=document.getElementById("help-response-"+id);await api("/api/worker/help-requests/"+id+"/respond",{method:"POST",body:JSON.stringify({message:input?input.value:""})});await loadWorkerHelp();await loadNext("worker-next")}catch(e){alert(e.message)}}
async function submitResourceFollowup(requestId,resourceId){try{const outcome=document.getElementById("resource-followup-outcome-"+requestId+"-"+resourceId);const note=document.getElementById("resource-followup-note-"+requestId+"-"+resourceId);await api("/api/worker/help-requests/"+requestId+"/resource-followups",{method:"POST",body:JSON.stringify({resource_id:resourceId,outcome:outcome?outcome.value:"",details:note?note.value:""})});await loadWorkerHelp();await loadNext("worker-next")}catch(e){alert(e.message)}}
async function submitWorkerHelp(){try{await api("/api/worker/help-requests",{method:"POST",body:JSON.stringify({blocker:document.getElementById("help-blocker").value,details:document.getElementById("help-details").value,urgency:document.getElementById("help-urgency").value})});document.getElementById("help-details").value="";await loadWorkerHelp()}catch(e){alert(e.message)}}
async function closeWorkerHelp(id){try{await api("/api/worker/help-requests/"+id+"/close",{method:"POST",body:"{}"});await loadWorkerHelp()}catch(e){alert(e.message)}}
function draftResourceFollowupUpdate(button){const requestId=button.getAttribute("data-request-id");const message=button.getAttribute("data-message")||"";const input=document.getElementById("help-update-"+requestId);if(input){input.value=message;input.focus()}}
async function reviewHelpRequest(id,state){try{const input=document.getElementById("help-update-"+id);const selector=document.getElementById("help-resources-"+id);const resource_ids=state==="WAITING_ON_WORKER"&&selector?Array.from(selector.selectedOptions).map(option=>option.value):[];const typedUpdate=input?input.value:"";const worker_visible_update=typedUpdate||(resource_ids.length?"A coordinator shared possible resources for your blocker. Contact each organization directly to confirm current eligibility and availability, then tell us what happened.":"");await api("/api/admin/help-requests/"+id,{method:"PATCH",body:JSON.stringify({state,worker_visible_update,resource_ids})});await loadAdmin()}catch(e){alert(e.message)}}
async function loadNext(target){const n=await api("/api/next-action");document.getElementById(target).innerHTML='<strong>'+n.title+'</strong><div class="muted">'+n.detail+'</div><div style="margin-top:10px"><span class="pill blue">'+n.stage.replaceAll("_"," ")+'</span></div>'}
async function loginAs(name){try{const b=await api("/api/login",{method:"POST",body:JSON.stringify({identifier:name,password:"TradeDemo123!"})});token=b.session_token;role=b.roles[0];user=name;document.getElementById("session").innerHTML="<strong>"+b.name+"</strong><br>"+role;const map={WORKER:"worker",EMPLOYER:"employer",CUSTOMER:"customer",ADMIN:"admin"};show(map[role]);if(role==="WORKER")loadWorker();if(role==="EMPLOYER")loadEmployer();if(role==="ADMIN")loadAdmin()}catch(e){document.getElementById("session").textContent=e.message}}
async function loadWorker(){await loadNext("worker-next");await loadWorkerReceipt();await loadWorkerHelp();const b=await api("/api/opportunities");document.getElementById("opps").innerHTML=b.items.map(o=>'<div class="item"><div class="row"><span class="pill '+(o.will_train?'green':'blue')+'">'+o.status+'</span><span class="pill">'+o.last_confirmed+'</span></div><strong>'+o.title+'</strong><div class="muted">'+o.employer+' · '+o.location+' · '+o.pay+'</div><div style="margin-top:10px"><span class="pill gold">'+o.fit+'</span></div><button class="btn" onclick="requestIntro(\''+o.id+'\')">Request introduction</button></div>').join("");await loadWorkerConv()}
async function requestIntro(id){try{const b=await api("/api/intros",{method:"POST",body:JSON.stringify({opportunity_id:id})});alert("Introduction "+b.state);await loadNext("worker-next");await loadWorkerReceipt();await loadWorkerConv()}catch(e){alert(e.message)}}
async function loadWorkerConv(){const c=await api("/api/conversations");const box=document.getElementById("worker-conv");if(!c.items.length){box.className="item muted";box.textContent="No accepted introduction yet.";document.getElementById("worker-meetings").innerHTML="";return}const conv=c.items[0];const msgs=await api("/api/conversations/"+conv.id+"/messages");box.className="item";box.innerHTML="<strong>Conversation unlocked</strong>"+msgs.items.map(m=>"<p><b>"+escapeHtml(m.sender_name)+":</b> "+escapeHtml(m.body)+"</p>").join("")+'<input id="wm" placeholder="Write a message"><button class="btn" onclick="sendMsg(\''+escapeHtml(conv.id)+'\',\'wm\')">Send</button>';const mt=await api("/api/meetings");document.getElementById("worker-meetings").innerHTML=mt.items.map(m=>{let outcome=m.employer_completion_report?'<div class="status">Employer reported interview completion. The employer outcome update is pending; this is not independent verification.</div>':"";if(m.employer_outcome){outcome='<div class="status"><strong>Employer-reported: '+escapeHtml(m.employer_outcome.status.replaceAll("_"," "))+'</strong><br>'+escapeHtml(m.employer_outcome.note||"No additional note.")+'<br>Record: '+escapeHtml(m.outcome_truth_state||m.employer_outcome.truth_state)+' · Authority: NONE</div>';if(m.worker_outcome_response){outcome+='<div class="status">Your response: '+escapeHtml(m.worker_outcome_response.response)+' · '+escapeHtml(m.worker_outcome_response.note||"No note supplied.")+'</div>'}else{outcome+='<input id="worker-outcome-note-'+escapeHtml(m.id)+'" maxlength="500" placeholder="Optional correction or context"><button class="btn green" onclick="respondMeetingOutcome(\''+escapeHtml(m.id)+'\',\'ACKNOWLEDGE\')">Acknowledge</button><button class="btn secondary" onclick="respondMeetingOutcome(\''+escapeHtml(m.id)+'\',\'DISPUTE\')">Dispute this update</button>'}}return '<div class="item"><strong>Interview · '+escapeHtml(m.state)+'</strong><div class="muted">'+escapeHtml(m.start_at)+'</div>'+(m.state!=="CONFIRMED"?'<button class="btn green" onclick="acceptMeeting(\''+escapeHtml(m.id)+'\')">Accept interview</button>':'')+outcome+'</div>'}).join("")}
async function loadEmployer(){await loadNext("employer-next");const b=await api("/api/partner/intros");document.getElementById("employer-intros").innerHTML=b.items.length?b.items.map(i=>'<div class="item"><strong>'+escapeHtml(i.worker_name)+'</strong><div class="muted">'+escapeHtml(i.opportunity_title)+' · '+escapeHtml(i.state)+'</div>'+(i.state==="PENDING"?'<button class="btn green" onclick="acceptIntro(\''+escapeHtml(i.id)+'\')">Accept introduction</button>':'')+'</div>').join(""):'<div class="item muted">No introduction requests yet. Switch to Worker and request one.</div>';const c=await api("/api/conversations");const box=document.getElementById("employer-conv");if(c.items.length){const conv=c.items[0],msgs=await api("/api/conversations/"+c.items[0].id+"/messages");box.className="item";box.innerHTML="<strong>Conversation open</strong>"+msgs.items.map(m=>"<p><b>"+escapeHtml(m.sender_name)+":</b> "+escapeHtml(m.body)+"</p>").join("")+'<input id="em" placeholder="Message Jordan"><button class="btn" onclick="sendMsg(\''+escapeHtml(conv.id)+'\',\'em\')">Send</button><button class="btn gold" onclick="proposeMeeting(\''+escapeHtml(conv.id)+'\')">Propose interview</button>'}const mt=await api("/api/meetings");document.getElementById("employer-meetings").innerHTML=mt.items.length?mt.items.map(m=>{if(m.employer_outcome){return '<div class="item"><strong>Outcome recorded · '+escapeHtml(m.employer_outcome.status.replaceAll("_"," "))+'</strong><div class="muted">'+escapeHtml(m.start_at)+' · '+escapeHtml(m.outcome_truth_state||m.employer_outcome.truth_state)+'</div><p>'+escapeHtml(m.employer_outcome.note||"No additional note.")+'</p>'+(m.worker_outcome_response?'<div class="status">Worker response: '+escapeHtml(m.worker_outcome_response.response)+' · '+escapeHtml(m.worker_outcome_response.note||"No note supplied.")+'</div>':'<div class="muted">Waiting for the worker to acknowledge or dispute this report.</div>')+'</div>'}if(m.state!=="CONFIRMED"){return '<div class="item"><strong>Interview · '+escapeHtml(m.state)+'</strong><div class="muted">'+escapeHtml(m.start_at)+' · Waiting for worker confirmation</div></div>'}if(!m.employer_completion_report){return '<div class="item"><strong>Confirmed interview · '+escapeHtml(m.start_at)+'</strong><p class="muted">After the interview takes place, report completion before entering an interview result.</p><button class="btn green" onclick="reportMeetingCompletion(\''+escapeHtml(m.id)+'\')">Mark interview complete</button><label>If the interview did not take place</label><select id="meeting-outcome-'+escapeHtml(m.id)+'"><option value="CANCELLED">Cancelled</option><option value="NO_SHOW">No-show reported</option><option value="RESCHEDULE_REQUESTED">Reschedule requested</option></select><input id="meeting-note-'+escapeHtml(m.id)+'" maxlength="500" placeholder="Worker-visible note (optional)"><button class="btn secondary" onclick="recordMeetingOutcome(\''+escapeHtml(m.id)+'\')">Report scheduling outcome</button><div class="muted">Employer-reported activity only; not independent verification.</div></div>'}return '<div class="item"><strong>Interview completion reported · '+escapeHtml(m.start_at)+'</strong><label>Worker-visible next step</label><select id="meeting-outcome-'+escapeHtml(m.id)+'"><option value="FOLLOW_UP">Follow-up pending</option><option value="OFFER_RECEIVED">Offer reported</option><option value="NOT_SELECTED">Not selected</option></select><input id="meeting-note-'+escapeHtml(m.id)+'" maxlength="500" placeholder="Worker-visible note (optional)"><button class="btn gold" onclick="recordMeetingOutcome(\''+escapeHtml(m.id)+'\')">Record outcome</button><div class="muted">Employer-reported only; not employment or credential verification.</div></div>'}).join(""):'<div class="item muted">No interview proposals yet.</div>'}

async function acceptIntro(id){await api("/api/partner/intros/"+id+"/accept",{method:"POST",body:"{}"});await loadEmployer()}
async function sendMsg(conv,input){const el=document.getElementById(input);if(!el.value)return;await api("/api/conversations/"+conv+"/messages",{method:"POST",body:JSON.stringify({body:el.value})});if(role==="WORKER"){await loadNext("worker-next");await loadWorkerReceipt();loadWorkerConv()}else{await loadNext("employer-next");loadEmployer()}}
async function proposeMeeting(conv){await api("/api/meetings",{method:"POST",body:JSON.stringify({conversation_id:conv,start_at:"Tomorrow 10:00 AM",end_at:"Tomorrow 10:30 AM"})});await loadNext("employer-next");alert("Interview proposed")}
async function acceptMeeting(id){await api("/api/meetings/"+id+"/accept",{method:"POST",body:"{}"});await loadNext("worker-next");await loadWorkerConv()}
async function reportMeetingCompletion(id){try{await api("/api/partner/meetings/"+id+"/completion-report",{method:"POST",body:"{}"});await loadEmployer();await loadNext("employer-next")}catch(e){alert(e.message)}}
async function recordMeetingOutcome(id){try{const status=document.getElementById("meeting-outcome-"+id).value;const note=document.getElementById("meeting-note-"+id).value;await api("/api/partner/meetings/"+id+"/outcome",{method:"POST",body:JSON.stringify({status,note})});await loadEmployer();await loadNext("employer-next")}catch(e){alert(e.message)}}
async function respondMeetingOutcome(id,response){try{const note=document.getElementById("worker-outcome-note-"+id).value;await api("/api/worker/meetings/"+id+"/outcome-response",{method:"POST",body:JSON.stringify({response,note})});await loadWorkerConv();await loadNext("worker-next")}catch(e){alert(e.message)}}
async function submitCustomer(){const b=await api("/api/customer/requests",{method:"POST",body:JSON.stringify({service_category:document.getElementById("service").value,description:document.getElementById("desc").value,location_text:document.getElementById("loc").value})});document.getElementById("customer-status").innerHTML='<div class="item"><strong>'+b.state+'</strong><div class="muted">Matched business: '+b.matched_business+'</div><span class="pill blue">'+b.truth_state+'</span></div>'}
async function loadAdmin(){const b=await api("/api/admin/control-tower");document.getElementById("metrics").innerHTML=Object.entries(b.counts).map(([k,v])=>'<div class="item"><div class="metric">'+v+'</div><div class="muted">'+k.replaceAll("_"," ")+'</div></div>').join("");const resources=await api("/api/admin/help-resources");const q=await api("/api/admin/help-requests");document.getElementById("admin-help").innerHTML=q.items.length?q.items.map(x=>'<div class="item"><strong>'+escapeHtml(x.worker_name)+'</strong><div class="muted">'+escapeHtml(x.blocker.replaceAll("_"," "))+' · '+escapeHtml(x.urgency.replaceAll("_"," "))+' · '+escapeHtml(x.state)+'</div><p>'+escapeHtml(x.details||"No additional details.")+'</p>'+(x.worker_visible_update?'<div class="status">'+escapeHtml(x.worker_visible_update)+'</div>':'')+(x.worker_responses&&x.worker_responses.length?'<div class="status"><strong>Worker replies</strong><br>'+x.worker_responses.map(r=>escapeHtml(r.message)).join("<br>")+'</div>':'')+(x.resource_followups&&x.resource_followups.length?'<div class="status"><strong>Resource follow-up reports</strong>'+x.resource_followups.map(f=>'<div style="margin-top:8px"><strong>'+escapeHtml(f.resource_name)+'</strong> · '+escapeHtml(f.outcome.replaceAll("_"," "))+' · '+escapeHtml(f.review_state||"SUBMITTED")+'<p>'+escapeHtml(f.details||"No additional details supplied.")+'</p><span class="pill">'+escapeHtml(f.truth_state)+' · Authority '+escapeHtml(f.authority_state)+'</span>'+(f.coordinator_triage?'<div class="status"><strong>Coordinator prompt · '+escapeHtml(f.coordinator_triage.priority)+'</strong><p>'+escapeHtml(f.coordinator_triage.next_step)+'</p><div class="muted">Human review required; no action was taken automatically.</div>'+(x.state!=="CLOSED_BY_WORKER"?'<button class="btn secondary" data-request-id="'+escapeHtml(x.id)+'" data-message="'+escapeHtml(f.coordinator_triage.next_step)+'" onclick="draftResourceFollowupUpdate(this)">Draft worker update</button>':'')+'</div>':'')+'</div>').join("")+'</div>':'')+(x.state!=="CLOSED_BY_WORKER"?'<label>Possible resources to share (choose up to 3)</label><select id="help-resources-'+escapeHtml(x.id)+'" multiple size="3">'+resources.items.filter(r=>r.blockers.includes(x.blocker)).map(r=>'<option value="'+escapeHtml(r.id)+'">'+escapeHtml(r.name)+'</option>').join("")+'</select>':'')+(x.state!=="CLOSED_BY_WORKER"?'<input id="help-update-'+escapeHtml(x.id)+'" placeholder="Optional worker-visible update" maxlength="500"><button class="btn secondary" onclick="reviewHelpRequest(\''+escapeHtml(x.id)+'\',\'IN_REVIEW\')">Mark in review</button><button class="btn gold" onclick="reviewHelpRequest(\''+escapeHtml(x.id)+'\',\'WAITING_ON_WORKER\')">Share & request worker follow-up</button>':'<span class="pill">Closed by worker</span>')+'<span class="pill blue">'+escapeHtml(x.truth_state)+'</span></div>').join(""):'<div class="item muted">No worker help requests recorded.</div>'}
loginAs("jordan");
</script></body></html>"""

@app.get("/", response_class=HTMLResponse)
def root():
    return HTML

@app.get("/app", response_class=HTMLResponse)
def app_page():
    return HTML
