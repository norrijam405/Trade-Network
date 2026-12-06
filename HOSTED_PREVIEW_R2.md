# Trade Network Hosted Preview R2

Purpose: remove Windows and frontend-build dependencies from the user-live gate while preserving the same critical product journey.

## Demo journey
Worker -> introduction -> Employer accept -> conversation -> message -> interview proposal -> Worker accept -> confirmed meeting -> Employer completion report -> private outcome -> Worker acknowledge/dispute.

Also:
Customer request -> matched business.
Admin -> Control Tower with UNKNOWN decision state.
Worker blocker -> Admin human review -> source-checked public resource options -> Worker follow-up. Resource sharing is not a provider referral, confirmed availability, or proof of assistance.

## Demo identities
Password: `TradeDemo123!`
- jordan / WORKER
- owner / EMPLOYER
- customer / CUSTOMER
- admin / ADMIN

## Truth
This is a hosted pilot preview with in-memory fictional data.
It is not production persistence, market validation, or regulatory verification.
## Interview outcome sequencing
- A mutually confirmed interview remains in preparation until the employer reports that it took place.
- The completion report is an employer statement with `EMPLOYER_CONFIRMED` truth and `NONE` authority; it is not independent verification.
- Offer, follow-up, or non-selection reports require that completion report.
- Cancellation, no-show, and reschedule reports remain available when the interview did not take place and cannot be combined with a completion report.
- Worker acknowledgement or dispute remains private and does not create a public rating or verified employment record.

## Worker-reported resource follow-through
- A worker may report what happened after contacting a resource shared on their own help request: help received, no help available, not eligible, unable to reach, referred elsewhere, not contacted yet, or still needs help.
- Reports are attached to the specific shared resource and request, are length-limited, and return the request to the coordinator review queue.
- Admin review marks submitted reports as reviewed and is visible in the worker's request history.
- Worker reports are SUPPORTED platform-recorded statements only. They do not independently verify eligibility, provider availability, assistance, employment, or resolution.
- The Control Tower counts recorded and pending resource follow-up reports; no request can be marked RESOLVED in this pilot.

## Coordinator triage prompts
- Admin help-request views receive an outcome-specific coordinator prompt and a priority hint for each worker resource follow-up.
- The prompt is a bounded human-review aid, not an automated decision, provider contact, eligibility determination, or resource-availability signal.
- The prompt remains hidden from the worker-facing API; workers see only their submitted report and its review state.
- Admin can copy a suggested next step into the worker-visible update field as an editable draft; nothing is sent until the coordinator explicitly submits the review action.
- A report of RECEIVED_HELP prompts the coordinator to ask whether the original blocker is actually cleared. It never resolves or closes the request automatically.
- NO_HELP_AVAILABLE and NOT_ELIGIBLE prompt review of alternative blocker-matched resources; UNABLE_TO_REACH prompts a contact-route check; REFERRED_ELSEWHERE prompts source validation; NOT_CONTACTED_YET prompts a supportive check-in; NEED_MORE_SUPPORT is flagged for prioritized human follow-up.

