# Product Requirements Document: ONE Record MCP Server

| | |
|---|---|
| **Version** | 0.1 (Draft) |
| **Status** | Draft for review |
| **Last updated** | May 2026 |
| **Owner** | TBD |
| **Reviewers** | Product, Engineering, Security, Legal |

---

## 1. Executive summary

The air cargo industry is mid-transition to **IATA ONE Record**, the new standard for shipment data exchange that, as of 1 January 2026, replaced Cargo-IMP and Cargo-XML as the preferred IATA standard. Adoption is real but uneven: roughly 70% of cargo participants are aware of the standard, ~50% report being ready, and the remainder — especially small/mid-sized forwarders and customs authorities — face high technical and cognitive barriers to adoption.

At the same time, the **Model Context Protocol (MCP)** is becoming the default integration layer between LLMs and external systems. Every cargo IT organization is now experimenting with internal AI agents, but no MCP server exists for ONE Record.

This document specifies the **ONE Record MCP Server**: an open-source, security-first MCP server that lets any LLM (Claude, ChatGPT, Cursor, internal agents) read from and write to any ONE Record-compliant node in natural language. The product is intentionally narrow in surface area, opinionated about security and compliance posture, and designed to win enterprise security reviews on day one rather than as an afterthought.

The MVP is buildable in 1–2 weeks; the secure, compliance-ready v1 in 3–4 weeks. The strategic moat is not the MCP code itself — it is the documented security posture, audit story, and MDA alignment that turn it from a hobby project into a deployable enterprise tool.

---

## 2. Background and problem statement

### 2.1 The ONE Record context

ONE Record is IATA's data-sharing standard for air cargo. Instead of point-to-point EDI messaging (Cargo-IMP, Cargo-XML), each shipment becomes a single, API-accessible digital record exchanged via JSON-LD over REST. The data model is a linked ontology — every `Shipment`, `Piece`, `DangerousGoodsDeclaration`, `Waybill`, `LogisticsEvent` is a typed resource with a stable URI, queryable across stakeholders.

Key facts:
- Endorsed by IATA's Cargo Services Conference as the preferred standard from 1 January 2026
- More than 200 companies in pilot programs; airlines representing ~72% of global AWB volume on track
- Network is decentralized by design — no central IATA server, many interoperable nodes
- Legal exchange between parties is governed by IATA's **Multilateral Data Agreement (MDA)**

### 2.2 Adoption pain points

Despite the deadline, adoption is uneven and slow. Stated barriers from the industry:

1. **Legacy system compatibility** — most stakeholders still operate Cargo-IMP, Cargo-XML, or proprietary EDI in parallel and will for years
2. **Cognitive complexity** — JSON-LD, RDF semantics, and the cargo ontology are intimidating to dev teams new to linked data
3. **PATCH semantics** — updating a single field requires constructing a Linked Data PATCH with ADD/DELETE triple operations; no human writes this by hand
4. **SME affordability** — large platform plays (CHAMP 1Neo-Connect, IBS, Riege, Descartes) work for tier-1 carriers but price out smaller forwarders
5. **"Where do I start" inertia** — even motivated teams don't know which use case to pilot first

### 2.3 The MCP opportunity

- MCP was donated to a Linux Foundation fund (Dec 2025) co-founded by Anthropic, Block, and OpenAI; it is becoming the industry-default LLM-to-tool protocol
- No ONE Record MCP server currently exists in any registry
- The semantic complexity of ONE Record is exactly the kind of friction LLMs eliminate when given the right tool surface

### 2.4 Existing tooling and gaps

| Tool | What it does | Gap |
|---|---|---|
| Riege one-record-converter | Cargo-XML XFWB/XFZB v3 → ONE Record JSON | Narrow message coverage; Java library; no AI |
| NE:ONE (Fraunhofer / ISO-Gruppe) | Open-source reference ONE Record server | Server infra, not a developer experience layer |
| CHAMP 1Neo-Connect | Sandbox + production platform | Closed, paid, vendor-bound |
| IATA-Cargo GitHub | Spec, ontology, OpenAPI, Postman collection | Reference only, not a working integration |
| Hackathon projects (OneAI, HAWB parsers, ULD damage AI) | AI experiments | None productized |

The gap is a thin, opinionated, security-first, open-source layer that lets any LLM speak ONE Record fluently.

---

## 3. Product vision

> **A stateless, security-first MCP server that makes any ONE Record node addressable from any LLM, with auth, audit, and compliance posture sufficient to pass enterprise security review on day one.**

Strategic positioning:
- **Open source, MIT licensed** — match IATA-Cargo's licensing and signal trust
- **Vendor-neutral** — not tied to any airline, forwarder, or platform vendor
- **Thin by design** — the MCP layer is small; the documentation, audit story, and ontology grounding are where the value lives
- **Distribution-first** — listed in MCP registries, demoed at IATA hackathons, referenced by the Digital Cargo Working Group

---

## 4. Goals and non-goals

### 4.1 Goals (in scope)

- Provide a complete MCP tool surface covering the core ONE Record API operations (read, write, subscribe, audit, access delegation, verification)
- Hide JSON-LD, RDF, and PATCH complexity from the LLM and end user
- Support five authentication strategies, configurable per upstream node
- Ship hash-chained, SIEM-streamable audit logging out of the box
- Validate write operations against the cargo ontology before submission
- Include a documented threat model, privacy posture, and MDA alignment statement
- Provide reviewer-ready deployment recipes (Docker, Helm, Claude Desktop config)
- Ship reproducible builds, SBOM, and signed releases

### 4.2 Non-goals (explicitly out of scope)

- **Hosted SaaS** — at launch, this is a self-hosted tool. Hosted offering is a possible v2 commercialization.
- **A document extraction or OCR product** — the legacy translator may invoke an LLM for unstructured input, but full document-extraction pipelines are a separate product idea.
- **A ONE Record server** — we are a client/proxy, not a server. NE:ONE already covers server reference implementation.
- **An MDA broker or signatory service** — the deploying org must have its own MDAs with its partners.
- **A general logistics agent** — out of scope to do route optimization, pricing, or other higher-level reasoning.
- **Compliance certification (SOC 2, ISO 27001) of the project itself** — we ship the evidence the deploying org's certification needs; we do not pursue our own certification at this stage.

---

## 5. Target users and personas

| Persona | Role | What they want |
|---|---|---|
| **Ops at a freight forwarder** | Day-to-day shipment tracking | Ask in plain English where a shipment is and what changed |
| **Cargo agent at an airline** | Bookings, updates, exception handling | Create and update logistics objects without writing JSON-LD |
| **IT integrator / developer** | Building integrations | Subscribe to events, prototype against sandbox, ship code faster |
| **Compliance officer** | Audit and oversight | Query audit trails, filter by status/date, demonstrate due diligence |
| **SME forwarder with no 1R stack** | Catching up to the standard | Translate legacy messages and publish without rebuilding their CMS |
| **Security reviewer at any of the above** | Approving the tool's use | Confirm the project meets their org's bar in <1 hour |

---

## 6. User scenarios

Six representative scenarios drive the design:

1. **Track in plain English.** *"What's the latest status of AWB 020-12345678, and are there any pending change requests?"* → MCP fetches Shipment + Audit Trail + Logistics Events from the airline's node and the LLM summarizes.

2. **Create dangerous goods piece.** *"Add a 50kg dangerous goods piece (UN1263, class 3) to shipment ABC with handling code RFL."* → MCP creates a `Piece` and a `DangerousGoodsDeclaration`, PATCHes the `Shipment` to link them.

3. **Subscribe to a webhook.** *"Subscribe https://mycorp.example/webhook to all status changes on this carrier's shipments arriving FRA tomorrow."* → MCP creates the right `Subscription` objects.

4. **Audit query.** *"Show me the audit trail of this MAWB between 1–15 May, only rejected change requests."* → Single call with `?status=REJECTED&updated-from=…&updated-to=…`.

5. **Legacy bridge.** *"Here's a Cargo-IMP FWB message — convert it and publish to my partner's server."* → MCP routes through Riege's converter for supported messages, LLM fallback for the rest, ontology validation, then POST.

6. **Access delegation.** *"I got a 403 on this Piece — file an access request to the holder."* → MCP creates an `AccessDelegation` request.

---

## 7. Product scope and phasing

### 7.1 MVP (Weeks 1–2): "Read-only ONE Record for any LLM"

Read-only tool surface, demo against NE:ONE public sandbox, distributed via MCP registries. This alone is a real product.

### 7.2 V1 (Weeks 3–4): "Write + the AI value-add"

Add write tools, ontology-grounded validation, explanation tooling. **Full security and compliance documentation lands here.**

### 7.3 V2 (Weeks 5–8): "Bridge legacy + multi-party workflows"

Legacy message translator, access delegation, verification request, optional managed deployment.

### 7.4 Beyond V2

Out of scope for this PRD. Possible directions: hosted SaaS, document-extraction pipeline, ONE Record copilot RAG chatbot — each becomes its own product.

---

## 8. Functional requirements

### 8.1 Tool surface

Tools group by intent. Tool names map but do not 1:1 mirror the ONE Record API endpoints — multi-step workflows are collapsed where the LLM would otherwise have to chain raw calls.

#### Read tools (MVP)

| Tool | Description | Wraps |
|---|---|---|
| `discover_server` | Get capabilities, supported versions, publisher info of a 1R node | `GET /` |
| `get_logistics_object` | Fetch any object by URI; optional `embedded=true`; optional `at=` for historical | `GET /logistics-objects/{id}` |
| `get_audit_trail` | History of changes on an object, filterable by status/date | `GET /logistics-objects/{id}/audit-trail` |
| `get_logistics_events` | Events attached to an object | `GET /logistics-objects/{id}/logistics-events` |
| `check_object_metadata` | Cheap existence/revision check | `HEAD /logistics-objects/{id}` |
| `search_shipment` | Resolve by AWB or business identifier | Composite, node-specific |

#### Write tools (V1)

| Tool | Description | Wraps |
|---|---|---|
| `create_logistics_object` | Typed object spec → valid JSON-LD → POST | `POST /logistics-objects` |
| `update_logistics_object` | Natural-language change → JSON-LD PATCH with ADD/DELETE ops | `PATCH /logistics-objects/{id}` |
| `subscribe_to_changes` | Set up a Subscription on a topic or object | `POST /subscriptions` |
| `request_access` | Issue an Access Delegation request | Action Requests endpoints |
| `signal_issue` | File a Verification Request | Verifications endpoints |

#### Bridge tools (V2)

| Tool | Description |
|---|---|
| `translate_legacy_message` | Cargo-IMP / Cargo-XML / pasted email → valid ONE Record JSON-LD draft |
| `explain_object` | Plain-English summary with relationships traced |
| `validate_against_ontology` | Run a draft object through SHACL/ontology rules |

### 8.2 Critical functional detail: the PATCH builder

The `update_logistics_object` tool is the technical heart of the product. ONE Record uses W3C Linked Data PATCH semantics: updating one field requires constructing a `Change` object containing multiple `Operation`s (ADD / DELETE) over triples, with explicit datatype IRIs, blank-node management, and revision tracking.

The tool takes a high-level intent:
```json
{
  "object_uri": "https://1r.acme.com/logistics-objects/abc-123",
  "field": "grossWeight",
  "from": {"value": 20, "unit": "KGM"},
  "to": {"value": 25, "unit": "KGM"}
}
```

…and emits the correct multi-operation `Change` body. This is non-negotiable for adoption — manual construction is the single largest source of friction in ONE Record today.

### 8.3 Ontology and validation

- Bundle the IATA cargo ontology (TTL) and ONE Record API ontology with the package
- SHACL validation runs locally before any write hits the upstream
- Errors surface as structured tool responses the LLM can explain to the user
- Ontology version is pinned per release; upgrades are explicit

---

## 9. Architecture

### 9.1 High-level data flow

```
User → LLM host (Claude / ChatGPT / agent) → MCP Server → ONE Record node(s)
                                                ↓
                              Ontology cache | Legacy converter | Auth layer
```

### 9.2 Key architectural properties

- **Stateless.** No database, no shipment-data cache, no persistent storage of payload contents. Process restart loses nothing about any shipment.
- **Per-node configuration.** One MCP instance can talk to many ONE Record nodes; each has its own auth strategy and policy scope.
- **Local ontology cache.** Schema in memory; this is public IATA artifact data, not customer data.
- **Audit log on local disk and/or streamed to SIEM.** Append-only, hash-chained.

### 9.3 Deployment modes

1. **Personal mode** — runs locally inside Claude Desktop / Cursor. User configures credentials for the partners they exchange with. Target: SMEs, individual ops staff, devs.
2. **Org mode** — deployed inside an organization, behind their existing IAM. Federates to OAuth/mTLS/SSO. Target: tier-1 carriers, large forwarders, GHAs.
3. **Demo mode** — points at NE:ONE public sandbox. No credentials needed. Target: anyone evaluating before installing.

---

## 10. Authentication and authorization

### 10.1 Auth strategies — five options, configured per upstream node

| Strategy | When it fits | Credential flow |
|---|---|---|
| **Passthrough header** | Org has its own auth gateway / SSO; MCP is just a protocol translator | Caller sets `X-Upstream-Authorization` (or arbitrary headers) on each MCP request; we forward verbatim, never persist |
| **Static bearer token** | Sandbox, dev, NE:ONE testbed | Token from env var or secrets file |
| **HTTP basic auth** | Legacy / internal deployments; org runs MCP as admin user | Username + password from env or secrets file; opt-in only with documented warnings |
| **OAuth2 client credentials** | Production B2B between organizations | Client ID/secret + token URL; MCP handles refresh, caches in-memory only |
| **mTLS** | Highest-assurance partners, common in airline IT | Cert + key paths; per-node trust store |

Plus an **arbitrary custom header** escape hatch for vendor-specific schemes (`X-API-Key`, etc.).

**Passthrough mode is the most important option for high-security deployments.** It means the org's strictest security team doesn't need to give the MCP any secrets at all. The org's own IAM mints short-lived tokens; the MCP becomes a stateless translator with effectively zero credential blast radius.

### 10.2 Per-node configuration example

```yaml
nodes:
  - base_url: https://1r.lufthansa-cargo.com
    auth:
      type: oauth2_client_credentials
      client_id_env: LH_CLIENT_ID
      client_secret_env: LH_CLIENT_SECRET
      token_url: https://auth.lufthansa-cargo.com/oauth/token

  - base_url: https://1r.cargolux.com
    auth:
      type: mtls
      cert_path: /etc/onerecord-mcp/cargolux.crt
      key_path: /etc/onerecord-mcp/cargolux.key

  - base_url: https://internal-1r.acme-forwarder.com
    auth:
      type: passthrough_header
      # Caller provides X-Upstream-Authorization on each call
      # MCP holds zero credentials for this node
```

### 10.3 Local authorization and guardrails

Even after upstream auth succeeds, the MCP enforces local policy:

- **Tool allowlist / blocklist** — disable specific tools per deployment
- **Read-only mode** — single flag disables all write tools regardless of upstream permissions
- **Write confirmation required** — every mutating call returns a preview first; second tool call with a confirmation token applies it
- **Per-node scope** — different nodes can have different modes
- **Rate limits per tool, per node, per session** — defense against runaway agents

```yaml
policy:
  default_mode: read_write
  require_write_confirmation: true
  disabled_tools: []
  rate_limits:
    update_logistics_object: 30/hour
    create_logistics_object: 60/hour
  nodes:
    https://1r.cargolux.com:
      mode: read_only
```

### 10.4 Confused-deputy protection

Credentials are bound to a specific base URL at config time. The auth resolver refuses to attach one node's token to a request going to a different node. This is a hard runtime check, not a convention.

---

## 11. Audit, logging, and observability

### 11.1 Audit log requirements

Every tool invocation produces one JSON line containing:

- Timestamp (ISO 8601 UTC)
- Principal (whoever the MCP authenticated)
- Tool name and arguments **schema** (not values)
- Target node URL
- Target object URI
- HTTP status, response size, latency
- Hash of the previous log entry (for tamper-evidence)
- Hash of payload (for integrity reference, never the payload itself)

Written to local disk **and** optionally streamed in real time to syslog, Splunk, Datadog, S3, or any SIEM the org runs. Real-time streaming is what makes after-the-fact tampering impossible — by the time someone could delete a local log, the SIEM already has it.

### 11.2 What we log vs. never log

| Logged | Never logged |
|---|---|
| Tool name, arguments *schema* (not values) | Credentials of any kind |
| Target URI | PII inside object payloads |
| HTTP status, response size, latency | Object body contents |
| Hash of payload (for integrity) | Authorization headers |
| Principal / caller identity | Cookies, session tokens |

Payloads are referenced by hash, never by value. If an auditor needs actual content, they retrieve it from the ONE Record server's own audit trail using the URI we logged. The MCP never becomes a secondary database of someone else's shipment data.

### 11.3 OpenTelemetry

Every upstream HTTP call gets a span, propagating standard trace headers so the deploying org can correlate MCP activity with its existing observability stack.

### 11.4 SIEM integrations (launch set)

- Local file (rotating, JSONL)
- Syslog
- S3 / object storage
- Splunk HEC
- Datadog logs intake

Additional integrations are a contributor template.

---

## 12. Data privacy and MDA alignment

### 12.1 The single-sentence privacy posture

> **The MCP server is a stateless protocol translator and never persists shipment data.**

Concretely:
- No database, no object cache, no temporary payload storage
- The ontology cache holds public schemas, not customer data
- The audit log holds metadata about access, not data accessed
- Process kill mid-request leaves nothing about the shipment on disk

This makes the MCP a transient processor with no retained personal data and minimizes its position under GDPR.

### 12.2 MDA alignment

The Multilateral Data Agreement governs ONE Record exchanges between parties. The MCP is not a substitute for, and is explicitly aware of, the MDA:

- The MCP does not sign anyone up for an MDA
- The MCP does not broker exchanges between parties who don't have one
- Data flowing through the MCP is governed by the MDAs the deploying org has signed with its partners
- The deploying org is the data exchange party; the MCP is infrastructure they use to execute exchanges they're already entitled to

A `LEGAL.md` document in the repo states this in plain language with a responsibility flow diagram.

---

## 13. Security posture

### 13.1 Threat model

| Threat | Description | Mitigation |
|---|---|---|
| **Credential exfiltration** | Malicious or buggy LLM coaxes MCP into leaking tokens via tool output | Credentials never appear in tool responses, error messages, or logs; redaction layer between upstream client and LLM-bound responses |
| **Prompt injection via upstream data** | Object field (e.g. `goodsDescription`) contains crafted text instructing the LLM to issue an unwanted write | Write tools require explicit user confirmation; tool descriptions mark data values as untrusted; "no-write mode" configurable per session |
| **Confused-deputy upstream calls** | MCP tricked into using Org A's credentials against Org B's server | Credentials bound to base URL at config time; runtime check refuses cross-node attachment |
| **Audit-trail tampering** | Attacker tries to hide a write after the fact | Append-only log, hash-chained entries, optional real-time streaming to external SIEM |
| **Supply-chain compromise** | Dependency or fork is backdoored | SBOM per release, Sigstore signing, pinned dependency hashes, Dependabot, no post-install scripts |

Each threat gets a dedicated section in `SECURITY.md` with the mitigation, how to verify it, and what residual risk remains.

### 13.2 Secrets management

Credentials never:
- appear in source code
- appear in default logs
- get baked into Docker images
- traverse the LLM (the LLM never sees them; only the MCP runtime does)
- get committed to disk by the MCP itself (OAuth tokens cached in-memory only, with TTL)

Loaded from one of: environment variables, mounted secrets files (read-only), HashiCorp Vault, AWS Secrets Manager, GCP Secret Manager, Azure Key Vault. Adapter interface is provided; three or four implementations ship on day one with a contributor template for the rest.

### 13.3 Supply-chain security

- **SBOM** as a release artifact (CycloneDX or SPDX), generated automatically by CI
- **Signed releases** via Sigstore with verifiable provenance attestation
- **Pinned dependencies** with hashes; no floating versions
- **Dependabot + automated CVE scans** on schedule, results visible in the repo
- **Reproducible Docker builds** with published image digest per release
- **No post-install scripts** — `pip install` runs zero arbitrary code

### 13.4 What we don't claim

Stated explicitly in repo documentation:
- We do not claim SOC 2 certification — we ship evidence the deploying org needs for theirs
- We do not act as a Trust Service Provider for the MDA
- We don't independently verify partner ONE Record servers' security posture
- The LLM is outside our trust boundary; prompt injection mitigations reduce but do not eliminate risk
- Passthrough mode is more secure but requires the org to operate its own auth infrastructure

---

## 14. Repository and documentation structure

Day-one structure (everything ships in the first public release):

```
onerecord-mcp/
├── README.md                   # Pitch + "why this passes security review" section
├── SECURITY.md                 # Threat model, mitigations, disclosure policy
├── PRIVACY.md                  # Data flow, what we log, what we don't
├── LEGAL.md                    # MDA alignment, liability stance
├── COMPLIANCE.md               # SOC 2 control mapping, GDPR posture
├── AUTHENTICATION.md           # The five strategies, when to use which
├── DEPLOYMENT.md               # Hardened defaults, network restrictions
├── docs/
│   ├── threat-model.md         # Per-threat deep dive
│   ├── audit-log-schema.md     # What an auditor gets
│   ├── data-flow.png           # One picture, one page
│   ├── soc2-evidence.md        # Which logs/configs map to which controls
│   └── reviewer-checklist.md   # For the security reviewer to tick off
├── examples/
│   ├── claude-desktop.json     # Personal mode
│   ├── docker-compose.yml      # Org mode
│   ├── kubernetes/             # Production helm chart
│   └── airgapped/              # Behind-corporate-firewall recipe
├── sbom/                       # CycloneDX SBOMs per release
└── src/                        # Code
```

The **reviewer-checklist.md** is the GTM unlock. It is a literal checklist a security reviewer signs in 20 minutes instead of weeks of investigation.

---

## 15. Technical stack and build plan

### 15.1 Stack

- **Language:** Python (first-class Anthropic MCP SDK; pip ecosystem; common in cargo IT)
- **MCP:** official `mcp` package
- **HTTP:** `httpx` (async, modern)
- **JSON-LD:** `pyld`
- **Ontology / SHACL validation:** `pyshacl`
- **Observability:** OpenTelemetry SDK

TypeScript is the secondary candidate if the team's bench skews that way.

### 15.2 Repo layout (code)

```
src/
├── server.py             # MCP entry point
├── tools/
│   ├── read.py
│   ├── write.py
│   ├── translate.py
│   └── access.py
├── onerecord/
│   ├── client.py         # httpx wrapper
│   ├── patch_builder.py  # JSON-LD PATCH constructor
│   ├── ontology.py       # local TTL + SHACL
│   └── auth/             # five strategies + adapters
├── audit/
│   ├── log.py            # hash-chained writer
│   └── sinks/            # syslog, S3, Splunk, Datadog
├── policy/               # rate limits, mode gates, confirmation flow
├── ontology/             # bundled IATA cargo + API ontology TTL
└── tests/                # tested against NE:ONE reference server
```

### 15.3 Build sequence (MVP, 2 weeks)

- **Days 1–2:** stand up NE:ONE locally, validate against the Postman collection
- **Days 3–5:** MCP server skeleton + read tools, tested via Claude Desktop
- **Days 6–8:** write tools — `create_logistics_object` first, then the PATCH builder
- **Days 9–10:** ontology validation, `explain_object`, `validate_against_ontology`

### 15.4 V1 sequence (Weeks 3–4)

- Auth abstraction with all five strategies + secrets adapters
- Audit logger with hash chaining + initial SIEM sinks (syslog, S3)
- Policy engine: read-only mode, tool allowlist, write confirmation, rate limits
- Full security/compliance documentation set
- SBOM + Sigstore in CI, signed first release

### 15.5 V2 sequence (Weeks 5–8)

- Legacy translator (`translate_legacy_message`): Riege wrapper + LLM fallback for unsupported messages
- Access delegation and verification tools
- Additional SIEM sinks (Splunk HEC, Datadog)
- Docker/Helm packaging, airgapped recipe
- Optional hosted variant for org-mode users who don't want self-host

---

## 16. Distribution and go-to-market

### 16.1 Channels

1. **MCP registries** — Anthropic's, OpenAI's, mcp.so. Free organic distribution; surface to anyone searching "logistics" or "cargo."
2. **GitHub + IATA-Cargo organization** — open a PR/issue on `IATA-Cargo/ONE-Record` linking the project; the maintainers are active in the working group.
3. **IATA hackathons** — Fraunhofer's NE:ONE team has placed in IATA hackathons; same playbook applies. Hackathons run 2–3× a year.
4. **Digital Cargo Working Group on LinkedIn** — a 30-second video of "Claude querying a shipment by AWB and updating its weight" lands hard with this audience.
5. **Design partner** — one mid-size forwarder or GHA gets early access in exchange for a case study and battle testing.

### 16.2 Launch artifacts

- 30-second demo video showing read + write against NE:ONE
- README with the security-reviewer-friendly section above the fold
- One blog post explaining the design philosophy ("security and audit on day one")
- Direct messages to ~20 named people in the IATA-Cargo GitHub commit history and working group rosters

### 16.3 Moat

The MCP layer itself is genuinely thin and replicable. The defensible position comes from:
- Documented security posture and audit story
- Ontology-version tracking and curated SHACL rules
- Curated prompt library and example deployments
- Reputation and presence in the IATA ecosystem (working group, hackathon track record)

---

## 17. Success metrics

### 17.1 Adoption

- GitHub stars, forks, dependent projects
- Number of distinct installations (telemetry opt-in only, anonymous)
- Listed and ranked in MCP registries
- Demoed or referenced at one IATA event within six months

### 17.2 Quality

- Upstream API call success rate (>99% for read, >95% for write)
- Ontology validation catch rate before submission
- Mean time to detect / patch CVEs in dependencies (<7 days)
- Audit log integrity verification passes on every release

### 17.3 Enterprise

- Number of organizations that complete a security review using the reviewer checklist
- Number of organizations in production use within 12 months (target: 5+)
- One named design partner case study within 6 months

### 17.4 Community

- Number of external contributors
- Number of supported SIEM sinks (community-contributed)
- Number of supported secrets backends (community-contributed)

---

## 18. Risks and open questions

### 18.1 Risks

| Risk | Impact | Mitigation |
|---|---|---|
| ONE Record API spec evolves and breaks compatibility | Medium | Pin API + ontology versions per release; document negotiation strategy |
| Riege converter scope is too narrow for legacy bridge | Low (V2) | Use it where it fits; LLM fallback for the rest |
| MCP standard itself evolves rapidly | Medium | Track official MCP releases; minor-version tracking |
| Industry skepticism of "yet another digital cargo initiative" | Medium | Open source, IATA-aligned, working group engagement |
| Prompt injection in production causes a bad write | High | Write confirmation required by default; read-only mode for high-risk contexts |
| Enterprise sales cycles are long even with great security docs | High | Start with personal-mode adoption; org-mode follows community traction |

### 18.2 Open questions to resolve before kickoff

- Which ONE Record API version to target first? **Proposal:** v2.2.0 (current endorsed) with cargo ontology 3.2.0
- Wrap Riege's Java library via subprocess or reimplement in Python? **Proposal:** wrap for MVP, port over V2 if needed
- License? **Proposal:** MIT, matching IATA-Cargo
- Telemetry: opt-in or off by default? **Proposal:** off by default; anonymous opt-in for install count only, never payload data
- What is the first "killer demo" prompt? **Proposal:** *"Find shipment AWB 020-12345678, summarize its status, and show me any pending change requests."*

---

## 19. Appendix A: ONE Record API mapping reference

Core resources of the ONE Record API specification (v2.2.0) and corresponding MCP tools:

| ONE Record resource | HTTP | MCP tool(s) |
|---|---|---|
| Server Information | `GET /` | `discover_server` |
| Logistics Objects | `POST /logistics-objects` | `create_logistics_object` |
| Logistics Objects | `GET /logistics-objects/{id}` | `get_logistics_object` |
| Logistics Objects | `PATCH /logistics-objects/{id}` | `update_logistics_object` |
| Logistics Objects | `HEAD /logistics-objects/{id}` | `check_object_metadata` |
| Audit Trail | `GET /logistics-objects/{id}/audit-trail` | `get_audit_trail` |
| Logistics Events | `GET /logistics-objects/{id}/logistics-events` | `get_logistics_events` |
| Subscriptions | `POST /subscriptions` | `subscribe_to_changes` |
| Notifications | server-to-server | (out of scope for MCP) |
| Action Requests | various | `request_access` |
| Access Delegations | various | `request_access` |
| Verifications | various | `signal_issue` |

---

## 20. Appendix B: Glossary

| Term | Definition |
|---|---|
| **ONE Record** | IATA's data-sharing standard for air cargo (API + data model + security spec) |
| **AWB** | Air Waybill — the contract of carriage and master shipment document |
| **MAWB / HAWB** | Master / House Air Waybill (carrier-level vs. forwarder-level) |
| **FWB / FHL** | Cargo-IMP messages for waybill and house manifest data |
| **XFWB / XFZB** | Cargo-XML equivalents |
| **Cargo-IMP** | Legacy IATA messaging standard (1975, character-limited ASCII) |
| **Cargo-XML** | XML-based IATA messaging standard (2010) |
| **MDA** | Multilateral Data Agreement — IATA's legal framework for ONE Record exchange |
| **GHA** | Ground Handling Agent |
| **PLACI** | Pre-Loading Advance Cargo Information (regulatory filing) |
| **JSON-LD** | JSON for Linked Data; ONE Record's serialization format |
| **RDF** | Resource Description Framework — the underlying linked data model |
| **SHACL** | Shapes Constraint Language — for validating RDF against rules |
| **MCP** | Model Context Protocol — open standard for connecting LLMs to external tools/data |
| **NE:ONE** | Open-source reference ONE Record server (Fraunhofer / ISO-Gruppe) |
| **COTB** | Cargo Operations Technology Board (IATA body that endorses ONE Record versions) |
| **DLC** | IATA Digital Leadership Charter |

---

*End of document.*
