# ADR-016: Deployment: the platform stays local, and the free-host check on record

**Status**: Accepted (2026-12-28): local-only. It was Proposed on 2026-12-26, with Railway Free and Neon Free as the one pair that passed the check; the owner declined the accounts and the public exposure on 2026-12-28, and this ADR now records that decision. The check below stays as the evidence, and as what to re-read if the owner ever reverses it.

**Date**: 2026-12-26 (accepted 2026-12-28)

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-005](ADR-005-real-time-protocol.md) (a sleeping host: lazy session rebuild and the startup sweeper), [ADR-009](ADR-009-persistence-and-contract-tests.md) (PostgreSQL), [ADR-010](ADR-010-guest-only-identity.md) (guest sessions, the Origin allowlist), [ADR-012](ADR-012-policy-agent-split-and-process-pool.md) (the process pool), [ADR-014](ADR-014-claude-opponent-and-cost-controls.md) (no paid model without a key and a budget), [ADR-015](ADR-015-docs-stack.md) (the same stance for the documentation site), [ADR-017](ADR-017-live-arena-and-watch-only-connections.md) (the arena), [ADR-018](ADR-018-observability.md) (logs and metrics)

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-80/spec.md`, `.knowledge/artifacts/tickets/BG-80/plan.md`, and `.knowledge/artifacts/tickets/BG-81/spec.md` (the acceptance, Q005)

## Context

The platform runs as one image (a uvicorn worker that serves the API, the match sockets and the built app, with a process pool for the bots) and PostgreSQL, and today it runs only on the owner's machine (`make docker-up`). The plan allows a public deployment only on a host that is **fully free** (PRD FR-510, OQ-01, risk RISK-08, PRE-13): the project is solo, the owner has approved no spend (PRD section 6.2), and creating an account, putting a card on file and exposing the app to the internet are the owner's decisions (`AGENTS.md`).

The plan named Hugging Face Spaces and Render, each with Neon's PostgreSQL. Free tiers change, so this ADR re-checks them on the day, against a list written first, and adds the other hosts that the search found. Nothing was signed up for, logged into or deployed: every line below comes from a provider's public page, read on **2026-12-26**.

## Decision

**The decision (accepted 2026-12-28): the platform stays local.** The owner declined to create the Railway and Neon accounts, to give a third party the private source, and to expose the app on a public address; they also declined to make the repository public (which GitHub Pages for the documentation would need, ADR-015). So nothing is deployed, there is no demo URL, no hosting configuration in the repository, and the README's animated demo stands in for a live link (PRD FR-510, risk RISK-08, milestone M6's "or an ADR records the local-only decision"). The platform runs on the owner's machine, natively (`make setup`, `make api`, `make dev`, with `make db-local-up` for PostgreSQL) or in Compose for whoever has Docker. Points 1 to 5 below are the research that led here, as written on 2026-12-26; the pair they name, the four confirmations and the settings list are what a reversal would start from, not a plan in progress.

1. **The checklist of "fully free".** A host passes only if every line holds. A line that the public pages do not settle is marked *Hold*: it passes on what the pages say and is confirmed at sign-up, before anything is deployed.

   | Line | A host is fully free only if |
   |---|---|
   | L1 | **No payment card** is asked at sign-up, for verification, or to lift a limit |
   | L2 | **No trial or one-time credit** that ends, after which the app stops, is deleted or is billed. A recurring allowance is fine if L3 holds |
   | L3 | **No paid add-on** for the app to work: the container, the database, its storage and the network are in the free plan, the app's needs (BG-75) fit in the allowance, and hitting a limit never creates a charge |
   | L4 | **The data lasts:** the database is not deleted, expired or lost after a few weeks, and a full one blocks writes without deleting |
   | L5 | **The container fits:** it keeps a WebSocket open, runs the process pool, and has at least the CPU and memory BG-75 measured (one core; 233 MiB with two pool workers and a hundred matches, target 330 MiB), with no persistent disk |
   | L6 | **Sleep and wake are survivable:** an idle stop or a restart loses no match and re-rolls no dice (BG-36), sockets reconnect (BG-24, ADR-005), the first visit waits about a minute at most, and the database's own sleep is handled |
   | L7 | **Operable without paid features:** migrations and the operator's commands run from the owner's machine, with no shell, cron or pre-deploy hook on the host |
   | L8 | **The terms allow the use:** a free, public, personal game with WebSockets and background compute, with no clause that forbids it or removes the data at will, and no demand that the private source go public |

   L1 to L6 are the ticket's list, with the database's lifetime split out as L4; L7 and L8 make explicit what the ticket calls "survivable" and "the terms allow the use".

2. **The result, today.** Marks: Pass, Fail, Hold, and a dash for a line not assessed because an earlier one failed. The sources are at the end.

   | Line | Hugging Face Spaces (Docker, CPU Basic) | Render Free + Render's free PostgreSQL | Render Free + Neon Free | Railway Free + Neon Free |
   |---|---|---|---|---|
   | L1 | - (follows from L3: a paid plan) | Hold: the docs say no card, and Render support has asked for one for anti-abuse checks | Hold: the same | Hold: "No credit card required" for the Trial and the Free plan; Neon: not required |
   | L2 | - | Pass: no trial, 750 free hours a month | Pass: the same | Hold: the $5 Trial ends after 30 days and the services stop, so the owner switches to the Free plan, whose $5 recurs each month |
   | L3 | **Fail:** a Docker Space needs a paid plan to create: PRO, $9 a month, though CPU Basic itself has no hourly cost | Pass | Pass | Hold: about $2 to $3 a month of the $5, estimated below; out of credit, the services stop and nothing is billed |
   | L4 | - (the disk is ephemeral, so an outside database would be needed) | **Fail:** the free database expires 30 days after creation and is deleted 14 days later | Pass: Neon deletes nothing; at 1 GB, writes stop | Pass: the same |
   | L5 | - (2 vCPU and 16 GB, but user id 1000 where the image runs as 10001) | **Fail:** 0.1 CPU, a tenth of the core BG-75 measured; 512 MB | **Fail:** the same: the TD 2-ply bot (0.62 s on an M4 Max core; an estimate of ten times that at a tenth of a core, unmeasured) would very likely miss its 5 s deadline and fall back | Pass: up to 1 vCPU and 0.5 GB; WebSockets "can stay open indefinitely" |
   | L6 | - (sleeps after 48 hours) | Hold: sleeps after 15 minutes, about a minute to wake | Hold: the same | Hold: sleeps after 5 to 10 minutes without outbound traffic, wake time not documented; Neon wakes in "a few hundred milliseconds" |
   | L7 | - | no shell, no persistent disk | no shell; pre-deploy and cron not covered | Hold: cron needs an upgrade; no shell needed |
   | L8 | - | - | - | Hold: the acceptable-use policy has no clause against it; the full terms could not be read here |
   | **Result** | **Fails L3** | **Fails L4 and L5** | **Fails L5** | **No line fails** |

   The other hosts, each stopped at its first failing line:

   | Host | First failing line | What the page says |
   |---|---|---|
   | Koyeb | L1 | One free web service (0.1 vCPU, 512 MB) and a free database limited to five hours of activity, but "We require a credit card to prevent fraud and abuse", with a $29 hold |
   | Fly.io | L1, L2 | "A new account gets $1 of one-time credit that expires after 7 days"; the $5 monthly allowance starts "once you add a card" |
   | Google Cloud Run | L1 | The free tier needs a billing account, and the Free Trial's "$300 in free Welcome credit" lasts 90 days and needs "a credit card or other payment method" |
   | Oracle Cloud Always Free | L1 | A payment card for identity verification, not charged unless the owner upgrades (Oracle's FAQ as a search result summarised it; the FAQ itself refused the fetch). Idle Always Free instances are reclaimed (CPU below 20% over seven days), which is what a quiet demo is |
   | Northflank Sandbox | L1 | "A valid payment method is required to help prevent abuse" |
   | AWS Free Plan | L2 | $100 of credit, up to $200, and the account closes after six months |
   | Vercel, Netlify, Cloudflare Workers | L5 | Serverless functions with a time or CPU cap, and no long-lived container with a process pool (a competitor's comparison page, used only for the caps) |

   Neon alone is the database that passes: the Free plan is $0, "permanent (not a trial)", needs no card, gives 1 GB a project and 100 compute-hours a month (a 0.25 CU compute for 400 hours), and its limits suspend compute or block writes and "None of these limits delete your data". Supabase's free database was not assessed: Neon passes, and the page read did not give its pausing rule.

3. **The finding: one pair passed.** One pair passes every line on the pages as read: **Railway Free for the app and Neon Free for the database**. This ADR was Proposed while the platform stayed local until the owner approved creating the two accounts; on 2026-12-28 the owner did not, and the ADR is accepted as the local-only decision above. No deployment configuration is added (Z113): no host file, no workflow, no change to the Dockerfile or Compose. The way to run it stays what the Deployment page and the README say.

4. **What the owner would approve, if the decision is ever reversed**, in this order:
   1. **Two accounts, no card:** a Neon account, and a Railway account verified through a GitHub account (without it Railway gives a "Limited Trial" with "restricted outbound network access and only a limited set of ports", which may block Neon).
   2. **How the source reaches Railway.** The repository is private. Railway builds the Dockerfile from it, so either Railway's GitHub app is given the repository or the files are uploaded from the owner's machine. Both give a third party the source (the concern ADR-015 had for the documentation), so this is a separate approval. The `.dockerignore` allowlist limits what an upload carries.
   3. **The four confirmations that only sign-up can give**, which stop the plan if any fails: no card is requested anywhere; the Trial can be switched to the Free plan, and services deploy on it; Railway's outbound traffic reaches Neon; the full Railway terms have no clause against the use. Then a recorded sleep and wake run on the live host.
   4. **A follow-up ticket** for the deployment itself: the production settings (below), the migration run, the smoke test and the README link.

5. **The settings a public deployment needs**, from the security review (the Deployment page lists them with the runbook):
   - `BG_ENV=production`, `BG_COOKIE_SECURE=true`, `BG_ALLOWED_ORIGINS` the one public origin, `BG_DATABASE_URL` Neon's direct (not pooled) URL from the host's secret store;
   - `BG_POOL_WORKERS=2` and `BG_ARENA_WORKERS=1`: the default is one worker for each processor the container sees, and each worker costs 53 MiB of the 512 MiB;
   - `BG_METRICS_ENABLED` unset (off), `BG_ANTHROPIC_API_KEY` and `BG_OPENAI_API_KEY` unset, and `BG_LLM_DAILY_BUDGET_USD=0` so that a key added by mistake is inert;
   - no host health check on `GET /api/v1/health` (see consequences).

## Rationale

- **A written list first** keeps "free" from bending to the host: the card, the trial and the database's lifetime are where free tiers usually end, and each line is the way one of the hosts in the plan failed.
- **Hugging Face Spaces fails on its own docs.** The Spaces overview says "Gradio and Docker Spaces run on compute and require a paid plan to create", and the pricing page puts that in PRO at $9 a month. The 2 vCPU and 16 GB would have been generous; the plan's first candidate is no longer free for a Docker app.
- **Render's free web service is a tenth of the core the numbers need,** and its free database is deleted after 44 days. Neon fixes the database, and not the CPU. A 0.1 CPU host would run the app, and a hundred matches at the pace of people would saturate it (BG-75: 10% to 22% of a full core), but the bots' ladder would not run as designed.
- **Railway Free fits BG-75's numbers.** The Free plan offers up to 1 vCPU and 0.5 GB for a service, which is the measured one core and about twice the 233 MiB. Its rates are $0.00000386 a GB-second of memory (about $10 a GB a month) and $0.00000772 a vCPU-second (about $20 a month). An idle server of 105 MiB costs about $1 a month, with both pool workers started about $2, and a busy core about $0.03 an hour, so $5 covers the idle server and roughly a hundred core-hours of load. These are estimates from the published rates and BG-75's memory, not a run on the host; the app holds a database connection, which Railway counts as activity, so it will rarely sleep.
- **Neon's compute allowance sets a rule for the app.** 100 compute-hours is 400 hours at the smallest size, about 17 days of a month. The database must therefore sleep when nobody plays: nothing in the server polls it (the kill switch is read only before a paid call, and no paid key is set), and the pool pings a connection before it uses it (BG-36), so a database that slept is reached again.
- **Stopping at "Proposed" was the owner's line, and the owner kept it.** The pair passes on paper, but an account, a GitHub grant to a private repository and a public URL are approvals that the owner did not give (2026-12-28), so the proposal became the local-only decision. A reversal would be a new ADR that supersedes this one, after the four confirmations of point 4 are made.

Alternatives considered:

- **Local-only, with no proposal:** the safe default. It was not the recommendation on 2026-12-26 because one pair passes and a live demo is worth the owner's decision; it is the decision of 2026-12-28.
- **Railway's own PostgreSQL instead of Neon:** one account fewer, but its memory and volume spend the same $5, and a volume made during the Trial is deleted 30 days after the credit ends. Neon's database costs nothing against it.
- **Render Free with Neon:** passes everything except the CPU. Kept as the fallback if Railway's confirmations fail, with the bots limited to the cheap rungs (`bot-td-2ply` would always fall back), which would change the product.
- **A paid host:** out of scope (PRD section 6.2).
- **A tunnel from the owner's machine (a free quick tunnel):** not assessed; it exposes the owner's computer, and a demo that is up only when the laptop is.

## Consequences

### Positive

- The decision, its evidence and the date are on record, and a reversal is concrete: two accounts, one grant, four confirmations.
- No cost and no exposure: nothing in the repository changes to prepare for a host that is not used, and no third party holds the source.
- The security review is done on paper before any public exposure, with the settings and the gaps written down.

### Negative

- **The proposal can go stale.** The likeliest drift is Railway's allowance: the Free plan's $5 a month is what its docs say today, and a competitor's article on free tiers in 2026 says $1 after the first month. Re-read the pages on sign-up day.
- **Availability is best effort.** When the month's credit runs out the services stop until the next cycle, and the first visit after a sleep waits. BG-36 means no match loses a roll, but a visitor may find the demo down.
- **A host health check on `GET /api/v1/health` would burn Neon's allowance.** That route asks the database (BG-36), so a monitor that polls it keeps the compute awake, and 400 hours is about 17 days. The deployment uses no such monitor.
- **No scheduler.** The free plans have no cron, so `backgammon-guests clean-up` and `backgammon-bots llm clean-up` are run by hand from the owner's machine, and finished arena exhibitions are kept for ever (ADR-017 left pruning for later). At 1 GB the database blocks writes; the size per match is not measured, so a deployment that is meant to live long needs the pruning first.
- **The server sets no security headers** (HSTS, a content security policy, `X-Content-Type-Options`, `frame-ancestors`, a referrer policy). The host's edge may add some; that is unverified, so a follow-up adds them before a public address is announced.
- The sleep and wake run, the host's CPU and memory, and the live smoke test stay unmeasured, since nothing is deployed.

### Neutral

- ADR-016 is written after ADR-017 and ADR-018 because the blueprint reserved its number.
- The Deployment page carries the runbook for the case the owner approves, and says what changes if not.

## Related Guidelines (Optional)

**Guidelines (Y###) - what to follow:**
- **Y100-SINGLE-RESPONSIBILITY**: the ADR records one decision, the host, and leaves the settings and runbook to the page.

**Anti-patterns (Z###) - what to avoid:**
- **Z113-SPECULATIVE-GENERALITY**: no host file, workflow or Dockerfile change is added for a host that has not been approved.
- **Z304-MISSING-EDGE-CASES**: the checklist covers the unhappy paths (sleep, a full database, an expired credit), not only the demo.

## References

Every page was read on 2026-12-26. A page that carried text addressed to automated readers (Fly.io's and Supabase's documentation) had that text ignored.

- Hugging Face: [Spaces overview](https://huggingface.co/docs/hub/spaces-overview) (Docker Spaces need a paid plan to create; CPU Basic 2 vCPU, 16 GB, non-persistent disk; free hardware sleeps), [Spaces GPU and hardware](https://huggingface.co/docs/hub/spaces-gpus) (48 hours to sleep), [Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker) (user id 1000, port 7860, data lost on restart), [Disk usage](https://huggingface.co/docs/hub/spaces-storage), [Pricing](https://huggingface.co/pricing) (PRO, $9 a month, hosts Docker Spaces on compute).
- Render: [Free](https://render.com/docs/free) (0.1 CPU, 512 MB, 750 hours, sleep after 15 minutes, about a minute to wake, no shell or persistent disk, a database that expires after 30 days and is deleted 14 days later), [Pricing](https://render.com/pricing), [a Render article on free tiers](https://render.com/articles/platforms-with-a-real-free-tier-for-developers-in-2026) (its own marketing: "No credit card is required"; used for the Railway allowance it quotes and the serverless caps), and [a community thread](https://community.render.com/t/free-but-credit-card-first/24630) found by search, where support says it may "request card details for verification purposes" (read as a search summary, not in full).
- Neon: [Pricing](https://neon.com/pricing), [Plans](https://neon.com/docs/introduction/plans), [Scale to zero](https://neon.com/docs/introduction/scale-to-zero), [the scale-to-zero guide](https://neon.com/docs/guides/scale-to-zero-guide) (does not say whether an idle open connection keeps a compute awake), [Terms of service](https://neon.com/terms-of-service) (no clause about the Free plan on the page read).
- Railway: [Pricing](https://railway.com/pricing) (the rates, "$0/month with $5 of monthly usage credits. No credit card required."), [Plans](https://docs.railway.com/pricing/plans), [the Free plan](https://docs.railway.com/pricing/free-plan) (Trial, Limited Trial, sleep, 1 project and 3 services at up to 1 vCPU and 0.5 GB, no cron), [public networking limits](https://docs.railway.com/networking/public-networking/specs-and-limits) (WebSockets), [acceptable use](https://railway.com/legal/fair-use), [terms](https://railway.com/legal/terms) (a summary only: the full text could not be read).
- Koyeb: [pricing FAQ](https://www.koyeb.com/docs/faqs/pricing), [pricing](https://www.koyeb.com/pricing). Fly.io: [pricing](https://docs.fly.io/about/pricing). Google Cloud: [Cloud Run pricing](https://cloud.google.com/run/pricing), [free cloud features](https://docs.cloud.google.com/free/docs/free-cloud-features). Oracle: [Always Free resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), [the free tier FAQ](https://www.oracle.com/cloud/free/faq.html). Northflank: [pricing](https://northflank.com/pricing). AWS: [Free Tier](https://aws.amazon.com/free/).
- GitHub: [private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/configuring-private-vulnerability-reporting-for-a-repository) (for public repositories).
- `.knowledge/05-operations/07-performance.md`: BG-75's numbers. `.knowledge/05-operations/06-deployment.md`: the settings, the runbook and the security review.
