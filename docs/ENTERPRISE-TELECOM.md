# Enterprise Telecom Reference

**Erik Ivan Rivera, DBA D3M13N 𖤐 CAPSULECRAFT** — Module 4 Capstone companion.
Browser edition: [`telecom.html`](../telecom.html) ·
Dashboard: [`index.html`](../index.html)

An architectural reference summarizing standard enterprise-telecommunications
practice — SIP trunking and SBC security, phased PBX-to-UCaaS/CCaaS migration,
and IVR/ACD call routing — and mapping each concept to this project's
Observer/Controller edge node.

## Corporate context & boundary — read first

**Verified corporate fact:** In June 2021, Waterfield Technologies — a
subsidiary of Waterfield Private Equity Fund I — acquired Altura Communication
Solutions. Waterfield's own news page lists the item as "Waterfield Acquires
Altura Communications" (Jun 2021):
<https://waterfield.com/waterfield-news/>. Altura, formerly focused on managed
communication services, unified communications, and enterprise voice (including
Avaya systems), now operates under the **Waterfield Tech** brand, whose
offerings span contact center, cloud communications (CCaaS), and
customer-experience software.

**Boundary:** This document is an architectural reference only. **No
affiliation, partnership, sponsorship, endorsement, or operational
relationship** with Waterfield Technologies, Waterfield Tech, or Altura
Communication Solutions is claimed or implied. Terms such as
"active-partner shared-organic-source injunction" do **not** correspond to any
documented legal ruling, technical standard, or corporate operation involving
these companies, and no such injunction is presented here as real. Company
names appear solely as public-record context for the architectures summarized
below. `external_actions_enabled = false` throughout this project: nothing
here contacts a carrier, SBC, PBX, or any company named above.

## Core components

Enterprise telecom integrates voice, video, messaging, and data over IP
protocols, in cloud-hosted, on-premises, or hybrid form.

- **PBX / UCaaS** — the private branch exchange manages internal extensions,
  call routing, voicemail, and transfers: on-premises IP-PBX hardware
  (e.g. Avaya, Cisco) or cloud-hosted Unified Communications as a Service.
- **SIP trunking** — connects the enterprise PBX to the PSTN over the internet
  using the Session Initiation Protocol, replacing analog/ISDN lines.
- **Session Border Controller (SBC)** — edge appliance or virtualized software
  securing, regulating, and normalizing SIP signaling and RTP media between
  internal networks and external carriers.
- **CCaaS** — Contact Center as a Service: high-volume interaction handling
  with IVR, automatic call distribution (ACD), and CRM integration.

### Deployment models

| Model | Infrastructure | Management | Typical fit |
|---|---|---|---|
| On-premises | Enterprise data centers | Internal IT / managed provider | Strict data residency; existing hardware investment |
| Cloud (UCaaS / CCaaS) | Multi-tenant or dedicated vendor cloud | Cloud provider | Distributed teams; rapid scaling; minimal hardware |
| Hybrid | Local gateways/SBCs + cloud control planes | Shared | Phased migration off legacy PBX |

### Key protocols

- **SIP** — call setup, modification, and teardown (signaling).
- **RTP / SRTP** — voice/video media packets; SRTP (RFC 3711) adds encryption.
- **WebRTC** — browser-native real-time media, commonly bridged to SIP by
  gateways/SBCs.
- **E.164** — the international telephone numbering plan used to format
  numbers globally.

## SIP trunking & SBC architecture

A production SIP trunk places an SBC at the network perimeter between internal
voice platforms (IP-PBX, UCaaS, CCaaS) and external PSTN carriers.

- **Back-to-back user agent (B2BUA):** the SBC terminates signaling on one leg
  and originates a new dialog on the other, isolating topology by stripping
  private addresses from Contact, Via, and Record-Route headers.
- **Media anchoring:** RTP is forced through the SBC rather than peer-to-peer,
  enabling encryption bridging (carrier RTP ↔ internal SRTP) and codec
  transcoding (e.g. Opus ↔ G.711).
- **Dynamic firewall / NAT traversal:** media ports are negotiated inside SDP,
  so the SBC inspects SDP to open UDP pinholes only for active calls and
  rewrites private NAT addresses.
- **Header normalization:** header-manipulation rules reconcile PBX/carrier
  dialect differences.
- **Interface isolation:** management, signaling, and media on separate
  interfaces/subnets.
- **Security baseline:** TLS 1.2+ for signaling, SRTP for media, RFC 4733
  (successor to RFC 2833) for DTMF.
- **1+1 active-standby failover:** redundant SBC pairs with virtual/floating
  IPs and state synchronization so calls survive a failure without endpoint
  re-registration storms.

### Standard SIP session lifecycle

| Phase | Exchange |
|---|---|
| Setup | `INVITE` (SDP offer: codecs, IP, port) → `100 Trying` → `180 Ringing` (or `183` early media) → `200 OK` (SDP answer) → `ACK` |
| Media | Bidirectional RTP/SRTP on the negotiated ports |
| Teardown | `BYE` → `200 OK` |

## PBX → UCaaS/CCaaS migration

### Phase 1 — Audit & network readiness

- Inventory every DID, toll-free number, hunt group, queue, and analog
  endpoint (fax, overhead paging, elevator phones, alarms).
- Validate QoS before migrating users — voice baselines: latency
  **< 150 ms**, jitter **< 30 ms**, packet loss **< 1%**; DSCP marking and
  SD-WAN traffic shaping prioritize RTP. Module 4's observer uses the same
  **30 ms jitter** figure as its failover threshold (SIMULATED jitter on the
  dashboard).

### Phase 2 — Number porting & coexistence

- Obtain Customer Service Records (CSRs) from the losing carrier; subscriber
  name, service address, and billing account number must match exactly or
  ports reject.
- Complex multi-line ports take roughly 15–30 business days; cut over only
  after a Firm Order Confirmation (FOC) date/time.
- Migrate in waves (pilot → branches → queues) with legacy and cloud in
  parallel via remote call forwarding or SBC trunk routing, plus a tested
  rollback path.

### Phase 3 — PSTN connectivity model

| Model | Who runs the SBCs | Carrier flexibility | Best fit |
|---|---|---|---|
| Vendor calling plans | UCaaS vendor | Locked to vendor footprint | Small/mid-size teams, minimal hardware |
| Operator Connect | Certified carrier | Participating operators | Single carrier SLA, no edge SBC hardware |
| Direct Routing / BYOC | Enterprise or MSP | Bring your own carrier | Existing carrier contracts, legacy coexistence, third-party CCaaS |

### Phase 4 — E911 compliance (US MLTS)

- **Kari's Law:** direct 911 dialing with no outbound prefix, plus automated
  on-site notification to security/front-desk personnel.
- **RAY BAUM'S Act (§506):** every 911 call transmits a dispatchable location —
  validated street address plus granular indoor detail (building, floor,
  room) — for fixed and nomadic softphone users alike.

## Call routing — IVR & ACD

IVR and ACD operate sequentially: the IVR captures caller intent and contains
self-service; the ACD then routes remaining callers to the right agent.

### Layer 1 — Interactive Voice Response

- **DTMF menus** (deterministic touch-tone) vs **conversational AI** (ASR/NLU
  bridged via MRCP) for natural-language intent.
- **Self-service containment:** account lookups via ANI/PIN against backend
  APIs/CRMs before a caller ever queues.

### Layer 2 — Automatic Call Distribution

- **Skills-based routing:** caller attributes (language, tier, specialty)
  matched to agent skill profiles.
- **Distribution algorithms:** longest-idle/uniform, least-talk-time,
  round-robin, simultaneous ring.
- **CTI screen-pop:** the SIP INVITE arrives with a data payload so the CRM
  profile and IVR transcript load as the softphone rings.

### Layer 3 — Queue management & overflow

- Dynamic overflow and skill relaxation when wait times breach SLA;
  virtual-queue callbacks that hold the caller's place.
- **Core metrics:** average speed of answer (ASA), abandonment rate, IVR
  containment rate, and service level (e.g. 80% answered within 20 seconds).

## Mapping to the Module 4 OC edge node

How the reference architectures correspond to this capstone — with honest
states. The dashboard and edge service *model* these concepts; they do not
operate real trunks, SBCs, or queues.

| Enterprise concept | Module 4 counterpart | State |
|---|---|---|
| SBC route pair / 1+1 failover | `primary-sbc-01` ↔ `failover-sbc-02` threshold decisions (`SELF_HEAL_FAILOVER` / `SELF_HEAL_RESTORE`) | ACTIVE — SIMULATED; reroutes no real traffic |
| QoS jitter budget (< 30 ms) | Observer loop jitter vs the 30 ms threshold | SIMULATED jitter (random 8–46 ms), not measured RTP |
| CDR / audit & compliance records | SHA-256 hash-chained ledger, JSONL export, MariaDB `oc_telecom_audit` schema | Ledger active in-tab; DB schema code-ready for Erik's hosting |
| NOC health monitoring | `/health` + `/verify` endpoints; dashboard health panel | Panel in-tab; FastAPI service code-ready for Termux |
| Secure trunk transport (TLS/SRTP) | Bearer-token HTTPS ingest bridge beside the database (port 443 path) | Code-ready (`ionos/ingest.php`); not deployed from the page |
| IVR/ACD routing logic | Deterministic decision function `decide_action()` — an inspectable routing rule, not a call router | SIMULATED; no calls handled |
| E911 / Kari's Law / RAY BAUM'S Act | Reference only — no emergency calling, location, or MLTS function exists in this project | Not implemented; not claimed |

## Sources

- Waterfield news page — Jun 2021, "Waterfield Acquires Altura
  Communications": <https://waterfield.com/waterfield-news/>
- Altura operating under the Waterfield Tech brand: Altura's LinkedIn presence
  (as supplied with the source material).
- Architecture summaries are standard enterprise-telecom practice (SIP/SDP,
  RTP/SRTP RFC 3711, DTMF RFC 4733, E.164 numbering, Kari's Law, RAY BAUM'S
  Act §506), restated here in summary form for reference.
