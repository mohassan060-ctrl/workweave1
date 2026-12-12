WORKWEAVE v0.13.0 — RETENTION EXPERIENCE AND OD NAVIGATION

Cumulative local-only update. See README_LOCAL_DEPLOYMENT.txt for installation. Back up your existing database; the archive excludes databases, virtual environments, credentials and caches.

Retention Centre: below-target units are highlighted first with rate, gap to the configured target, departures, headcount and available reported feedback. Missing rates are distinguished from healthy retention. Ask AI what to do selects the flagged unit and fills the chat composer; the user submits the message and authorises any external request. Detailed evidence, analytics, saved plans and reports remain available. The assistant is anchored on desktop. Descriptive alerts are not predictions or established causal explanations.

OD Studio: current and proposed charts use a signed virtual camera, permitting continuous pan beyond the diagram in all directions. Scroll pans by default, Ctrl+scroll or pinch zooms, and mouse-wheel zoom is configurable. Fit recentres the diagram. The prior diagnosis and Structural Impact features remain.

Natural-language routing recognises break/split/divide and subdepartment requests, including active draft revision. Specific retention follow-ups such as What should I do about this? are routed within the retention context. Model instructions emphasise preserving existing reporting lines where possible and avoiding circular chains. Validation rejects invalid drafts and describes the loop; no automatic retries or silent repair. Existing positions remain preserved. No live provider credentials used in testing.

QA: 138 Python tests (6 subtests), existing Node chart/diagnosis/advisory tests, and Chromium interaction checks via a local API bridge passed. Browser checks covered current, pre-redesign and proposed chart panning and Ctrl+wheel zoom, and retention flag prompt population. The exact two user redesign requests were verified at routing level, not through a live provider. Physical Windows touchpad gestures, actual AI output quality and Windows installation were not independently tested.
