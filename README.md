Branchin
From GitHub branch to an isolated, shareable testing environment.

Branchin is a developer infrastructure platform designed to create
temporary, isolated preview and testing environments from GitHub
repositories. A developer connects a repository, selects a branch or
exact commit, configures an environment, and asks Branchin to build and
run the application. Branchin then exposes a unique preview URL, reports
deployment progress, and cleans up resources when the environment is
stopped or expires.

Project stage: Pre-MVP / architecture and engineering-planning
baseline
Documentation baseline: November--December 2026
Implementation status: Not verified by the available project
documentation. This README deliberately distinguishes completed design
work from software that has actually been implemented.
Contents
- 1. What Branchin does
- 2. The problem
- 3. Product goals and MVP scope
- 4. How the product is expected to
  work
- 5. Architecture at a glance
- 6. Technology baseline
- 7. Core domain model
- 8. Deployment lifecycle
- 9. Security model
- 10. API design
- 11. Frontend experience
- 12. Repository structure
- 13. Development setup
- 14. Project progress: where things
  stand
- 15. Remaining implementation
  roadmap
- 16. MVP definition of done
- 17. Important architectural decisions and open
  questions
- 18. Risks and known constraints
- 19. Documentation map
- 20. Contributing and working
  principles
1. What Branchin does
Branchin aims to remove the manual infrastructure work involved in
testing application changes.

Today, teams often share a staging server, manually configure temporary
deployments, or ask someone with infrastructure access to provision an
environment. This makes parallel development and review slower and
creates conflicts between developers.

Branchin's intended workflow is:
1. Connect a GitHub account or organization.
2. Select an accessible repository.
3. Create a project and a logical environment.
4. Choose a branch or commit.
5. Configure build settings, environment variables, resource limits,
   and expiry.
6. Submit a deployment request.
7. Branchin retrieves the exact source revision and builds the
   application.
8. An execution host starts the application in a constrained runtime.
9. Branchin performs health checks and activates a preview route.
10. The developer tests the application through a unique URL.
11. The environment can be stopped, redeployed, or removed; expiry
    triggers automated cleanup.
The core product promise is:

A developer should be able to get a working, isolated test environment
without manually managing servers, containers, and routing.
2. The problem
Branchin addresses several recurring problems in software delivery:
- Shared staging conflicts: one developer's deployment can
  overwrite another developer's test environment.
- Infrastructure overhead: temporary environments require compute,
  networking, configuration, secrets, and cleanup.
- Slow feedback: QA engineers and reviewers cannot always access
  the exact version of a feature being discussed.
- Production risk: teams may test changes in shared or
  production-like systems without sufficient isolation.
- Idle infrastructure cost: environments often remain running long
  after testing has finished.
Branchin is intended for small engineering teams, startups, backend and
full-stack developers, QA engineers, and agencies that need repeatable
temporary environments.
3. Product goals and MVP scope
MVP goals
The first usable release should support:
- Account registration and authentication.
- Organization/workspace creation and membership.
- GitHub App installation and repository discovery.
- Branch and exact commit selection.
- Project and manually created environment management.
- Environment-level variables and secrets.
- Asynchronous deployment requests.
- Docker image building on execution infrastructure.
- Isolated application runtime provisioning.
- Health checks and unique HTTPS preview URLs.
- Deployment status, events, and logs.
- Stop, restart, redeploy, delete, and expiry workflows.
- Automatic cleanup and resource accounting.
- Organization-level authorization and resource limits.
Explicitly out of scope for the initial MVP
- Kubernetes orchestration.
- Multi-cloud infrastructure management.
- A complete replacement for CI/CD systems.
- Production application hosting as the primary product.
- Automatic pull-request preview creation (future scope).
- Advanced autoscaling and multi-region execution.
- Custom domains and advanced billing.
- A native mobile application.
- A visual Dockerfile or build-pipeline editor.
The MVP is a focused testing-environment platform, not a general-purpose
cloud provider.
4. How the product is expected to work
Main user journey
Developer
   |
   v
Create account and organization
   |
   v
Install / connect GitHub App
   |
   v
Select repository
   |
   v
Create Branchin project
   |
   v
Create logical environment
   |
   v
Choose branch or exact commit
   |
   v
Configure build and runtime settings
   |
   v
Submit deployment request
   |
   v
Control Plane validates and schedules work
   |
   v
Execution Plane retrieves source and builds image
   |
   v
Runtime starts and passes health checks
   |
   v
Proxy activates the environment route
   |
   v
Developer tests through a unique HTTPS URL
   |
   v
Stop, delete, or automatic expiry and cleanup
Important product concepts
- A Project represents a repository-backed application
  configuration inside an organization.
- An Environment is a long-lived logical resource, such as
  development, feature-review, or qa.
- A Deployment is a request to deploy a particular source revision
  to an environment.
- A Deployment Attempt is one execution of that deployment.
  Retrying creates another attempt; it does not erase the previous
  attempt's history.
- A Runtime Instance is the actual running application workload.
- An Environment Route maps a public hostname to the currently
  eligible runtime.
These are separate domain concepts and should not be collapsed into a
single environment or deployment record.
5. Architecture at a glance
Branchin is designed around a strict separation between the Control
Plane and the Execution Plane. A proxy layer provides public
access to healthy environments.
Control Plane
The Control Plane manages Branchin itself. Its responsibilities include:
- Authentication and authorization.
- Organizations, memberships, projects, and environments.
- GitHub App integration and source identity.
- Deployment requests and lifecycle state.
- Scheduling and capacity decisions.
- Durable metadata and audit history.
- Event publication and status APIs.
- Desired preview-route state.
The Control Plane must never execute customer Dockerfiles or application
commands.
Execution Plane
The Execution Plane runs repository-controlled build and application
workloads. Its responsibilities include:
- Fetching the exact source revision.
- Verifying and safely extracting source archives.
- Building Docker images in an isolated build environment.
- Starting and stopping application runtimes.
- Enforcing CPU, memory, disk, process, and network restrictions.
- Running health checks and reporting runtime state.
- Cleaning up resources and reconciling host state.
Execution hosts must be treated as potentially compromised. Customer
workloads must not receive access to the Docker socket, platform
credentials, or internal control services.
Proxy layer
The proxy layer is responsible for:
- TLS termination.
- Resolving Branchin preview hostnames.
- Forwarding traffic to the correct runtime.
- Applying versioned route changes.
- Reporting the route state it has actually applied.
The database stores desired route state; the proxy reports observed
state. Reconciliation repairs differences.
Logical architecture
                         DEVELOPER
                             |
                             v
                       REACT DASHBOARD
                             |
                           HTTPS
                             |
                             v
                    DJANGO REST API
                             |
              +--------------+--------------+
              |              |              |
              v              v              v
          PostgreSQL       Redis         GitHub App
          (source of       (queue and
           truth)          transient events)
              |              |
              |              v
              |        Scheduler / Workers
              |              |
              |       authenticated internal
              |          communication
              |              |
              |              v
              |        EXECUTION PLANE
              |        - source retrieval
              |        - isolated build
              |        - image storage
              |        - runtime containers
              |        - health checks
              |              |
              |              v
              +------> Route state / Proxy Agent
                             |
                             v
                      CENTRAL REVERSE PROXY
                             |
                             v
                       PREVIEW URL / HTTPS
This is a logical view, not a claim that all components have already
been deployed.
Infrastructure topology
The MVP baseline uses three infrastructure roles:
  Role                                Main responsibilities
  Control Plane VM                    Django API, PostgreSQL, Redis,
scheduler, control-plane workers

  Execution VM(s)                     Execution worker, Docker Engine,
build isolation, runtime workloads,
host agent
Proxy VM                            Central reverse proxy, TLS,
routing, proxy agent
The initial topology intentionally avoids Kubernetes and unnecessary
microservices. The central proxy is a known single point of failure in
the first topology; recovery and reconciliation are required.
6. Technology baseline
The following is the documented target baseline. Some
implementation-level choices remain open and must not be mistaken for
completed integrations.

  Area                              Baseline
  Frontend                          React
Backend API                       Python, Django, Django REST Framework
Authoritative metadata database   PostgreSQL
Queue / transient coordination    Redis
Background execution framework    Pending final ADR / approval
Source control integration        GitHub App
Containerization                  Docker Engine on Linux execution hosts
Build/runtime isolation           gVisor or equivalent; pending validation
Public routing                    Central reverse proxy plus host-local routing/agent
API style                         Versioned REST API, asynchronous deployment operations
Live deployment updates           WebSockets plus REST state refresh
Infrastructure orchestration      Linux VMs; Kubernetes-free MVP
Database authority
The early PRD mentioned MongoDB, but the later HLD, database design, and
engineering LLD establish PostgreSQL as the intended authoritative
metadata store. The architecture should not dual-write MongoDB and
PostgreSQL. The database decision must be formally approved in the ADR
baseline before migrations are treated as final.

Redis is not the source of truth for deployments, attempts,
reservations, or routing state. Those records must be recoverable from
PostgreSQL.
7. Core domain model
The primary ownership hierarchy is:
Organization
   |
   +--- Memberships --- Users
   |
   +--- GitHub Installations
   |        |
   |        +--- Repositories
   |
   +--- Projects
            |
            +--- Environments
                    |
                    +--- Deployments
                    |       |
                    |       +--- Deployment Attempts
                    |               |
                    |               +--- Runtime Instances
                    |
                    +--- Environment Variables
                    |
                    +--- Environment Routes
Supporting infrastructure entities include execution hosts, execution
workers, build artifacts, build reservations, runtime allocations,
deployment events, outbox events, consumer inbox records, audit logs,
and idempotency records.
Important data rules
- A user may belong to multiple organizations.
- Organization membership and role determine access to
  organization-owned resources.
- A project and its connected repository must belong to the same
  organization.
- An environment belongs to one project and may have multiple
  historical deployments.
- A deployment is tied to an immutable source commit once accepted.
- Each retry creates a new deployment attempt.
- Each attempt uses an immutable configuration snapshot.
- A failed candidate deployment must not replace the currently healthy
  deployment.
- Environment secrets are encrypted and never returned in ordinary
  read APIs.
- Capacity reservations and runtime allocations must have explicit
  ownership and release behavior.
- Lifecycle history is append-only and must not be confused with
  transient queue messages.
8. Deployment lifecycle
Deployment creation is asynchronous. The API validates and persists the
request, records durable dispatch intent, and returns an acceptance
response. It must not wait for the full build and runtime startup
process.
Expected deployment stages
1. Request validation and authorization.
2. Deployment and attempt creation.
3. Capacity selection and reservation.
4. Queue publication / worker dispatch.
5. Source retrieval and exact commit verification.
6. Safe source extraction.
7. Isolated Docker build.
8. Image artifact recording.
9. Runtime allocation and startup.
10. Readiness / health checks.
11. Versioned preview-route activation.
12. Deployment success and event publication.
A deployment should be considered successful only after the runtime is
healthy and the intended route is confirmed active.
State and reliability principles
- Persist state transitions in PostgreSQL.
- Use transactions for related state changes.
- Use a transactional outbox (or an approved equivalent) so database
  commits and event publication cannot silently diverge.
- Make consumers idempotent because messages can be delivered more
  than once.
- Use leases and fencing generations to prevent stale workers from
  mutating current state.
- Apply bounded, failure-type-dependent retries.
- Reconcile database state with actual host, container, reservation,
  and proxy state.
- Never activate an older route generation over a newer deployment.
- Preserve the last healthy deployment if a candidate deployment
  fails.
9. Security model
Security is a core product requirement because Branchin runs code from
connected repositories. Authenticated users and repositories are not
automatically trusted.
Trust boundaries
1. Browser to Control Plane.
2. GitHub to Branchin.
3. Control Plane to Execution Plane.
4. Execution Plane to customer build/runtime workloads.
5. Public internet to preview routes.
Required controls
- Organization-scoped authorization on every protected resource.
- Secure password/session handling, revocation, and rate limiting.
- GitHub webhook signature verification and duplicate-delivery
  handling.
- Least-privilege GitHub App permissions and short-lived installation
  tokens.
- Authenticated worker and proxy-agent communication.
- No customer access to Docker daemon sockets or privileged host
  interfaces.
- Strong build and runtime isolation, validated before external
  workloads are enabled.
- CPU, memory, disk, process, time, and concurrency quotas.
- Restricted network egress and blocked access to internal services
  and cloud metadata.
- Encrypted environment secrets with key material stored separately.
- Secret redaction from logs, events, error responses, and queue
  payloads.
- Safe archive extraction to prevent traversal, symlink escape, and
  archive bombs.
- Strict hostname and proxy-target validation.
- Audit events for sensitive operations.
- Backups, restore tests, monitoring, and incident procedures.
Launch blocker: Public execution of arbitrary customer workloads
must remain disabled until the chosen isolation boundary and network
restrictions have passed security validation.
10. API design
The public API is versioned under:

/api/v1

Organization-owned resources are scoped through organization
identifiers. Resource identifiers are UUIDs unless an external provider
identifier is explicitly required.

The API specification covers:
- Authentication and user sessions.
- Organizations and organization overview.
- Memberships and invitations.
- GitHub App installation and repository discovery.
- Projects.
- Environments and environment variables.
- Deployments and deployment attempts.
- Runtime operations.
- Deployment logs and events.
- Usage and limits.
- Notifications.
- Internal scheduler, worker, and proxy-agent communication.
- Health and readiness endpoints.
API conventions
- Standard success and error envelopes with a request/correlation ID.
- HTTP 202 Accepted for long-running deployment operations.
- Cursor-based pagination for collections.
- Bounded page sizes.
- Idempotency keys for operations that can create duplicate resources
  or expensive work.
- Transactional state changes and explicit concurrency controls.
- Consistent 401, 403, 404, 409, 422, 429, and
  service-error semantics.
- No stack traces, secrets, internal hostnames, or database details in
  public responses.
The API specification is a contract/design document; its existence does
not mean every endpoint is implemented.
11. Frontend experience
The planned frontend is a developer-focused React dashboard.
Primary navigation
- Dashboard
- Projects
- Environments
- Deployments
- Usage
- Settings
Main screens
- Sign up, sign in, email verification, password reset.
- Organization creation and organization selector.
- Organization dashboard.
- GitHub connection and repository selection.
- Project list, creation, overview, and settings.
- Environment list, creation, overview, and configuration.
- Deployment creation and confirmation.
- Deployment details, timeline, logs, and events.
- Organization members and GitHub integration settings.
- Basic usage and execution-plan information.
UX principles
- Make deployment status and current stage immediately understandable.
- Clearly distinguish request acceptance from deployment completion.
- Show the previous healthy deployment when a candidate fails.
- Use REST as the authoritative state source and WebSockets for
  low-latency notifications.
- Recover state after WebSocket disconnects.
- Never redisplay stored secret values.
- Explain errors, impact, retry safety, and the next available action.
- Prefer clear operational information over decorative complexity.
12. Repository structure
The engineering LLD proposes a modular monolith for the Control Plane,
with separately runnable worker/agent processes where trust and
infrastructure boundaries require them. The exact repository layout is a
proposed convention and should be finalized when the actual repository
is inspected.

At a conceptual level, the codebase will need modules for:
- Identity and sessions.
- Organizations, memberships, and authorization.
- GitHub integration.
- Projects and configuration.
- Environments.
- Deployments and attempts.
- Scheduling and capacity management.
- Queue/event publication and consumption.
- Execution worker and host agent.
- Build and image adapters.
- Runtime provisioning and health checks.
- Proxy routing and proxy agent.
- Logs, events, and notifications.
- Cleanup and reconciliation.
- Shared observability and operational utilities.
- React application and API client.
Do not create a separate network microservice for every domain module.
Split components when they need a distinct trust boundary, scaling
profile, deployment lifecycle, or operational ownership.
13. Development setup
Current limitation: The available project documents describe the
target local development topology, but do not provide verified
repository-specific setup commands, dependency versions, environment
variable names, or migration state. Those details should be added after
checking the actual source repository.
Intended local components
- Django REST API.
- React frontend.
- PostgreSQL.
- Redis.
- Background worker / scheduler processes.
- Docker Engine.
- Execution worker and host agent.
- Reverse proxy / routing components.
These components may initially run on one trusted development machine
while preserving their logical boundaries.
Local development safety
- Use trusted sample repositories only.
- Do not run arbitrary customer Dockerfiles on a personal development
  machine.
- Keep secrets and local configuration out of version control.
- Do not expose PostgreSQL, Redis, or Docker Engine publicly.
- Do not treat local Docker as sufficient isolation for hostile
  multi-tenant workloads.
Setup documentation still to add
Once the repository implementation is available, document:
1. Supported OS and runtime versions.
2. Required system dependencies.
3. Environment configuration and secret provisioning.
4. Database creation and migrations.
5. Redis and worker startup.
6. Backend and frontend startup.
7. Test and lint commands.
8. Local execution-host and proxy setup.
9. Sample deployment walkthrough.
10. Troubleshooting and cleanup.
14. Project progress: where things stand
This section is intentionally explicit. It separates
design/documentation completed from implementation verified.
14.1 Completed: product and engineering design work
Based on the project files available for this README, the following
design artifacts have been prepared:
  Area                    Artifact / result       Status
  Product definition      PRD v1.0 with problem,  Documented
audience, goals, scope,
user journey,
functional and
non-functional
requirements            

  High-level architecture Control Plane /         Documented
Execution Plane
separation and MVP
infrastructure topology 

  Architecture decisions  ADR register with       Documented; approvals
accepted-by-HLD,        remain relevant
proposed,
pending-validation, and
pending-approval
distinctions            

  Engineering design      Code-Level Engineering  Documented
LLD v1.0 with module
boundaries, contracts,
lifecycle,
implementation phases,
and acceptance gates    

  Database                PostgreSQL database     Documented
design and ERD,
including tenant,
deployment, attempt,
runtime, routing, and
reliability entities    

  API                     Versioned REST API      Documented
specification and
execution contracts     

  Infrastructure          Local development,      Documented
private alpha,
production topology,
networking, deployment,
recovery, and
monitoring baseline     

  Security                Threat model, trust     Documented
boundaries, threat
register, and required
mitigations             
UI/UX                   Navigation, screens,    Draft documented
user journeys,
interaction behavior,
and UX acceptance
criteria
The design has progressed beyond an initial idea: the product scope,
core architecture, domain model, API surface, infrastructure direction,
threat model, and implementation gates have been written down.
14.2 What is not verified as implemented
The available documents are architecture and planning artifacts. The
Code-Level Engineering LLD explicitly describes itself as a design
document, not source code. The documents do not provide evidence that
the following software milestones have been completed:
- A working backend and frontend repository.
- CI pipeline and repeatable local setup.
- Database migrations applied and tested.
- Registration, login, session management, and tenant authorization
  implemented.
- GitHub App installation and repository/commit retrieval working end
  to end.
- Project and environment APIs implemented.
- Deployment/attempt persistence and asynchronous dispatch working.
- Scheduler and atomic capacity reservations working.
- Execution worker fetching and building a real repository.
- Build sandbox selected and security-validated.
- Runtime provisioning and health checks working.
- HTTPS preview routing working.
- Logs and live status updates working.
- Stop/restart/delete/expiry cleanup working.
- Failure recovery, load tests, backup restore, and security
  acceptance completed.
This is not a claim that none of these have been started. It means
their implementation status cannot be established from the design
documents alone. Update this section only after checking the source
repository, tests, running services, and deployment evidence.
14.3 Current project stage
Best-supported status: Architecture and engineering planning are
substantially documented; implementation progress is unverified; the
project should be treated as pre-MVP until an end-to-end working
deployment is demonstrated.

The next practical step is not to add more broad architecture
documentation. It is to inspect the current repository, reconcile it
against the engineering LLD, and establish a verified implementation
checklist.
14.4 Progress tracker
Use this table as the source of truth during implementation. Change a
status only when the exit evidence exists.
  Milestone         Scope             Current           Exit evidence
evidence-based
status            
  M0                Architecture      Design            Approved ADRs, resolved conflicts, reviewed
closure           documented;       threat model
approvals/open
decisions need
confirmation      

  M1                Engineering       Not verified      Repeatable setup, CI green, health
foundation                          endpoints, secrets separated

  M2                Identity and      Not verified      Auth, membership, authorization, audit,
tenancy                             cross-tenant negative tests

  M3                GitHub            Not verified      App installation, repository/branch/commit
integration                         listing, webhook verification

  M4                Project and       Not verified      Project APIs, validated configuration,
configuration                       write-only secrets, immutable snapshots

  M5                Async deployment  Not verified      Durable deployment/attempt records,
control plane                       idempotency, outbox, status API

  M6                Scheduler and     Not verified      Host registry, heartbeat, atomic
capacity                            reservations, leases, queue limits

  M7                Source and build  Not verified      Exact commit retrieval, safe archive
handling, sandboxed build, logs and artifact

  M8                Runtime and       Not verified      Constrained runtime, health checks, resource
health                              ownership and cleanup

  M9                Preview routing   Not verified      HTTPS hostname, route agent, activation
acknowledgement, reconciliation

  M10               Lifecycle and     Not verified      Stop/restart/redeploy/cancel/delete/expiry
cleanup                             without orphaned resources

  M11               Operational       Not verified      Metrics, alerts, backups, restore test,
readiness                           runbooks, failure drills
M12               Controlled beta   Not verified      End-to-end acceptance on staging and
explicit risk sign-off
15. Remaining implementation roadmap
The engineering LLD defines a dependency-led sequence. The following is
the recommended execution order.
Step 1 --- Architecture closure
Resolve and approve the decisions that affect schema, API, security, and
execution:
- PostgreSQL as the sole authoritative metadata database.
- Canonical Organization / Workspace terminology.
- Worker framework and event-consumption model.
- Authentication and session strategy.
- Environment, deployment, and attempt lifecycle semantics.
- Build isolation technology and validation plan.
- Proxy implementation.
- Local image storage and same-host scheduling constraint.
- Secret encryption and key management.
- Transactional outbox and reservation semantics.
Deliverable: an approved architecture baseline and an implementation
backlog with no blocking ambiguities.
Step 2 --- Engineering foundation
- Establish the repository and branch strategy.
- Create backend and frontend application foundations.
- Add configuration/secrets separation.
- Establish linting, tests, and CI.
- Add health/readiness endpoints and structured logging.
- Make local setup repeatable.
Deliverable: a deployable skeleton that the team can run
consistently.
Step 3 --- Identity and tenancy
- Implement user identity and sessions.
- Implement organization creation and membership roles.
- Enforce organization-scoped authorization.
- Add audit events and cross-tenant negative tests.
- Build the authentication and organization onboarding UI.
Deliverable: a user can securely create and access an organization.
Step 4 --- GitHub integration
- Configure the GitHub App.
- Implement installation callback and state validation.
- Persist installations securely.
- List repositories, branches, and commits.
- Resolve and pin an exact commit SHA.
- Verify and deduplicate webhooks.
- Handle repository permission revocation.
Deliverable: an organization can connect GitHub and select an exact
source revision.
Step 5 --- Projects and configuration
- Implement project CRUD and repository binding.
- Validate Dockerfile and build-context configuration.
- Define runtime resource and expiry settings.
- Add environment variables and secret handling.
- Produce immutable deployment configuration snapshots.
Deliverable: a project and its environment configuration can be
validated before scheduling.
Step 6 --- Deployment control plane
- Implement Environment, Deployment, and DeploymentAttempt
  persistence.
- Define state-transition policies.
- Implement idempotent deployment creation.
- Add durable outbox-based dispatch intent.
- Add deployment status and history APIs.
Deliverable: a deployment request is durably accepted and can be
queried without running a build in the API request.
Step 7 --- Scheduler and capacity
- Register execution hosts and capabilities.
- Track heartbeats and health.
- Implement tier-aware host placement.
- Reserve capacity atomically.
- Add worker leases and fencing generations.
- Enforce queue limits, concurrency, and queue-wait policies.
- Reconcile stale reservations and leases.
Deliverable: deployments are assigned only to eligible hosts without
overcommitting capacity.
Step 8 --- Source retrieval and build
- Retrieve the exact GitHub source revision.
- Verify source identity/checksum.
- Safely extract archives.
- Enforce workspace, timeout, and resource limits.
- Run builds inside the selected isolation boundary.
- Capture and redact logs.
- Persist image digest and artifact metadata.
Deliverable: a supported sample repository builds on an execution
host with verifiable output.
Step 9 --- Runtime and health
- Add image/runtime adapters.
- Enforce the same-host constraint while images are locally stored.
- Start runtimes with CPU, memory, disk, and network restrictions.
- Track runtime ownership.
- Implement startup/readiness checks and periodic health monitoring.
- Clean up failed startup resources.
Deliverable: a built application starts and becomes healthy on an
execution host.
Step 10 --- Preview routing
- Configure wildcard DNS and TLS.
- Implement central and host-local proxy behavior.
- Add authenticated proxy-agent communication.
- Apply versioned route updates.
- Require route activation acknowledgement.
- Remove stale routes and reconcile after restarts.
Deliverable: a healthy runtime is reachable through its unique HTTPS
preview URL.
Step 11 --- Lifecycle and dashboard
- Implement stop, restart, redeploy, cancel, delete, and expiry.
- Add idempotent cleanup and orphan reconciliation.
- Build environment and deployment dashboards.
- Add logs, events, REST refresh, and WebSocket updates.
- Add basic usage and resource views.
Deliverable: users can operate and diagnose environments across
their lifecycle.
Step 12 --- Hardening and controlled beta
- Run tenant-isolation and security tests.
- Test hostile build inputs and network restrictions.
- Inject worker, Redis, database, host, and proxy failures.
- Run capacity and performance tests.
- Verify backups and restoration.
- Establish alerts, runbooks, rollback, and a deployment kill switch.
- Complete a controlled staging/beta acceptance run.
Deliverable: a security-reviewed MVP ready for a controlled user
group.
16. MVP definition of done
Branchin should not be called MVP-complete merely because a Docker image
can be built or a container can be started manually.

The complete acceptance scenario is:
1. A user registers and authenticates.
2. The user creates or joins an organization.
3. The user connects a GitHub App installation.
4. The user selects an accessible Dockerized repository.
5. The user selects a branch and an exact commit.
6. The user configures required environment variables and resource
   limits.
7. The user creates a project/environment and requests a deployment.
8. The API returns an asynchronous acceptance response backed by
   durable state.
9. Branchin retrieves the exact source revision.
10. Branchin safely extracts and builds the source in an isolated
    environment.
11. Branchin starts the application with enforced runtime limits.
12. The application passes its health/readiness check.
13. The proxy activates the correct HTTPS preview route.
14. The user opens the application and inspects deployment logs.
15. The user can stop and restart or redeploy the environment.
16. The environment expires or is deleted.
17. Runtime, route, image/workspace, reservation, and other owned
    resources are cleaned up.
18. No orphaned containers, networks, routes, ports, or reservations
    remain.
19. Recovery and retry tests show that failures do not corrupt state or
    create duplicate resources.
20. Security and operational launch gates are signed off.
17. Important architectural decisions and open questions
The ADR document distinguishes decisions established by the HLD from
proposals that still require approval or validation. That distinction
must be preserved.
Established architectural direction
- Separate Control Plane and Execution Plane.
- Keep customer workload execution outside the API process.
- Use explicit scheduler and capacity-manager responsibilities.
- Reserve capacity before publishing execution work.
- Use asynchronous deployment APIs.
- Combine REST state refresh with WebSocket notifications.
- Treat PostgreSQL-backed state as authoritative.
- Use explicit deployment attempts and lifecycle transitions.
- Keep execution infrastructure separate from customer-facing
  management.
- Use bounded retries, cleanup, and reconciliation.
- Avoid Kubernetes in the initial MVP.
Decisions that need confirmation or validation
- Formal approval of PostgreSQL as the sole metadata database.
- Final worker framework and queue-consumer model.
- Organization versus Workspace as canonical product/API terminology.
- Authentication, access-token, refresh-token, session, and WebSocket
  strategy.
- Build sandbox choice and security/performance validation.
- Proxy product and route-application mechanism.
- Stop/restart/redeploy behavior and hostname continuity.
- Same-host image build/runtime constraint until image transfer or
  registry support exists.
- Transactional outbox, reservation, lease, and event-delivery
  semantics.
- Secret encryption/key storage and rotation mechanism.
Do not silently change an accepted architectural decision. Record
material changes in a new ADR and update dependent documents.
18. Risks and known constraints
  Risk / constraint       Why it matters          Required response
  Untrusted build and     Could compromise hosts  Strong isolation,
runtime code            or other tenants        network controls,
security validation

  Docker daemon           Could provide           Keep daemon access
privileges              host-level control      within trusted host
components

  Cross-tenant access     Could expose            Organization-scoped
repositories, logs, or  authorization and
secrets                 negative tests

  Queue duplication or    Could create duplicate  Durable outbox,
loss                    or missing work         idempotent consumers,
reconciliation

  Worker/host failure     Could leave uncertain   Leases, heartbeats,
runtime state           fencing, host
reconciliation

  Local image storage     Images may not be       Enforce same-host
available on another    build/runtime until
host                    transfer/registry
exists

  Proxy single point of   Preview URLs may become Recovery procedure and
failure                 unavailable             route reconciliation

  Resource exhaustion     Can affect other        Reservations, quotas,
tenants and increase    bounded concurrency,
cost                    expiry

  Secret leakage          Could compromise        Encryption, restricted
customer systems        decryption, redaction
Incomplete operational  Failures may be hard to Metrics, alerts,
readiness               detect or recover       backups, restore tests,
runbooks
19. Documentation map
The project documentation currently includes:
  Document                                       Purpose
  Branchin PRD.md                              Product requirements, target users,
MVP scope, user journey, success
criteria

  Branchin HLD.md                              High-level architecture, system
boundaries, component
responsibilities

  Branchin Architecture Decision Records.pdf   Architectural decisions, statuses,
open approvals, decision governance

  BRANCHIN LLD 1.1.md                          Low-level design and engineering
contracts

  Branchin_Code_Level_Engineering_LLD.pdf      Module-level implementation
blueprint, lifecycle, testing,
milestones, acceptance gates

  API Architecture.md                          API resources, endpoint contracts,
execution semantics

  Branchin PostgreSQL Database Design.md       Relational data model, constraints,
indexes, persistence rules

  Infrastructure and Design.md                 Infrastructure topology, network
boundaries, deployment and recovery

  Security & Threat Model.md                   Assets, trust boundaries, threats,
mitigations, security acceptance

  UI UX.md                                     Navigation, screens, journeys,
interaction behavior, UX acceptance

  HLD Diagram.png                              High-level architecture visual
BRANCHIN ERD.png                             Database entity-relationship visual
These documents are design references. Their existence does not by
itself prove implementation, approval, or production readiness.
20. Contributing and working principles
Branchin should be developed in small, verifiable vertical increments.
- Keep security and cost as design constraints from the beginning.
- Keep the Control Plane away from customer-controlled execution.
- Prefer a modular monolith over premature microservices.
- Treat PostgreSQL as the durable source of truth once the database
  ADR is approved.
- Make deployment operations asynchronous, idempotent, observable, and
  recoverable.
- Preserve deployment and attempt history.
- Validate authorization at every organization-owned resource
  boundary.
- Test failure paths, not only the happy path.
- Do not enable public arbitrary workloads before isolation
  validation.
- Do not mark a milestone complete without its migrations, tests,
  authorization, failure handling, observability, documentation, and
  rollback evidence.
Definition of progress
A feature is complete only when its acceptance criteria pass and the
supporting security, reliability, and operational requirements are met.
A design document, endpoint list, mock screen, or successful manual demo
is useful progress, but is not a substitute for a tested end-to-end
implementation.
Branchin --- Make every branch testable.