# Security and Compliance

Clients will ask: "Is my data safe, and is cold email legal?"

This document answers both questions in simple language.

It is a summary, not legal advice. For legal questions, the client should speak
to their own lawyer.

---

## 1. What data we handle

| Data | Why we need it |
|---|---|
| Business contact details | To send outreach |
| Campaign content | To send emails |
| Sending account details | To connect SMTP or Brevo |
| Opens, clicks, replies | To report results |
| Unsubscribe requests | To stay compliant |
| Billing details | To invoice the client |

We do not need or ask for personal passwords for the client's main inbox.

---

## 2. How we protect data

- **Encrypted credentials** — Sending account passwords are stored encrypted,
  not in plain text.
- **Access control** — Each client can only see their own data.
- **Secure login** — Access tokens are short-lived and refreshed securely.
- **HTTPS** — Traffic between the browser and the platform is encrypted.
- **Suppression list** — Unsubscribed and bounced contacts are blocked
  automatically.
- **Limited access** — Only the people who need access can view client data.

Do not claim certifications we do not hold (for example SOC 2 or ISO 27001)
unless they are actually completed.

---

## 3. Email compliance

Cold email rules differ by country. We follow these basic rules everywhere:

1. **Identify the sender.** Every email includes the company name.
2. **Include a physical address.** Every email includes the company address.
3. **Provide unsubscribe.** Every email has a working unsubscribe link.
4. **Honour unsubscribe fast.** Requests are processed automatically and
   immediately.
5. **Support one-click unsubscribe.** Required by Gmail and Yahoo for bulk
   senders.
6. **Keep a suppression list.** Unsubscribed and hard-bounced addresses are
   never contacted again.
7. **Respect cooldowns.** The same contact is not emailed repeatedly in a short
   period.
8. **Do not buy lists.** We do not use purchased email lists.

### Country notes

| Region | Main rule to know |
|---|---|
| United States | CAN-SPAM: identify the sender, no false subject lines, honour opt-out |
| European Union / UK | GDPR / UK GDPR: lawful basis, data minimisation, right to erasure |
| India | DPDP Act: consent and purpose limitation |
| Canada | CASL: consent and sender identification |

The client is responsible for confirming that their use case is allowed in their
market.

---

## 4. Legal basis for outreach

For business-to-business email, common bases are:

- **Legitimate interest** (EU/UK) — relevant business offer, minimal data,
  easy opt-out.
- **Existing business relationship** — a prior enquiry or purchase.
- **Consent** — the contact opted in.

We do not send to personal email addresses or to sensitive categories.

---

## 5. Data retention

| Data type | Retention |
|---|---|
| Campaign and lead data | While the account is active |
| Logs | [X] days |
| Billing records | [X] years (as required by tax law) |
| Deleted client data | Removed within [X] days of request |

---

## 6. Data deletion and export

The client can request:

- **Export** — a copy of leads, campaigns, and results in CSV or JSON.
- **Deletion** — permanent removal of their data.

We respond to these requests within [X] business days.

---

## 7. Sub-processors

We use trusted third parties to deliver the service. Examples:

| Provider | Purpose |
|---|---|
| [HOSTING PROVIDER] | Server hosting |
| [EMAIL PROVIDER] | Sending email |
| [AI PROVIDER] | Email writing and lead scoring |
| [PAYMENT PROVIDER] | Billing |

The current list is available on request. We inform clients before adding a new
sub-processor that handles personal data.

---

## 8. Incident response

If a security incident affects client data, we will:

1. Contain the incident.
2. Notify affected clients within [72] hours.
3. Explain what happened and what data was affected.
4. Describe the fix and prevention steps.

---

## 9. Client responsibilities

The client agrees to:

- Use only lawful contact data.
- Not send to purchased or scraped personal email lists.
- Keep their own account credentials safe.
- Respond to unsubscribe and complaint requests.
- Follow the rules in this document.
- Tell us immediately if they suspect a security issue.

---

## 10. Questions

For security or compliance questions, contact:

- **Name:** [YOUR NAME]
- **Email:** [SECURITY EMAIL]
- **Response time:** [1] business day

---

## 11. Document control

| Field | Value |
|---|---|
| Version | [1.0] |
| Last updated | [DATE] |
| Review date | [DATE] |
