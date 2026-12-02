-- 050: corrected inspections, versioned grouping results, ticket void/return lifecycle.
--
-- A fold survey can be corrected by volunteers and re-clustered.  Every clustering
-- run is stored as a grouping revision; exactly one revision per survey is active.
-- Tickets always reference concrete crease_groups rows, which stay frozen as the
-- historical grouping even after a newer revision becomes effective.

CREATE TABLE grouping_revisions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    survey_id bigint NOT NULL REFERENCES fold_surveys(id),
    job_id bigint REFERENCES jobs(id),
    revision_no integer NOT NULL CHECK (revision_no > 0),
    state text NOT NULL DEFAULT 'staged' CHECK (state IN ('staged','active','superseded')),
    noise_count integer,
    activation_summary jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    activated_at timestamptz,
    UNIQUE (survey_id, revision_no)
);

ALTER TABLE fold_surveys ADD COLUMN active_revision_id bigint REFERENCES grouping_revisions(id);
ALTER TABLE crease_groups ADD COLUMN revision_id bigint REFERENCES grouping_revisions(id);
CREATE INDEX crease_groups_revision_idx ON crease_groups(revision_id);

-- Cluster numbers are assigned per clustering run (OPTICS labels restart at 0),
-- so the old per-survey uniqueness becomes per-revision.
ALTER TABLE crease_groups DROP CONSTRAINT IF EXISTS crease_groups_survey_id_cluster_no_key;
ALTER TABLE crease_groups ADD CONSTRAINT crease_groups_revision_cluster_no_key
    UNIQUE (revision_id, cluster_no);

-- The original clustering job (migration 020/030) is revision 1 and stays active.
INSERT INTO grouping_revisions(survey_id, job_id, revision_no, state, noise_count, activated_at)
SELECT s.id, s.job_id, 1, 'active', s.noise_count, now()
FROM fold_surveys s
WHERE s.state = 'clustered'
ON CONFLICT (survey_id, revision_no) DO NOTHING;

UPDATE fold_surveys s
SET active_revision_id = r.id
FROM grouping_revisions r
WHERE r.survey_id = s.id AND r.revision_no = 1 AND s.active_revision_id IS NULL;

UPDATE crease_groups g
SET revision_id = r.id
FROM grouping_revisions r
WHERE r.survey_id = g.survey_id AND r.revision_no = 1 AND g.revision_id IS NULL;

-- Volunteer corrections against a recorded inspection.  Retired points are kept so
-- historical group memberships and issued-ticket snapshots remain intact.
CREATE TABLE survey_corrections (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    survey_id bigint NOT NULL REFERENCES fold_surveys(id),
    job_id bigint REFERENCES jobs(id),
    actor_id bigint REFERENCES users(id),
    note text,
    point_count integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE scuffed_points ADD COLUMN retired boolean NOT NULL DEFAULT false;

-- Memberships are versioned too: the same reading may belong to a group in every
-- revision, so the old global unique on point_id becomes unique per revision.
ALTER TABLE crease_members DROP CONSTRAINT IF EXISTS crease_members_point_id_key;
ALTER TABLE crease_members ADD COLUMN revision_id bigint REFERENCES grouping_revisions(id);
UPDATE crease_members m
SET revision_id = g.revision_id
FROM crease_groups g
WHERE g.id = m.group_id AND m.revision_id IS NULL;
CREATE UNIQUE INDEX crease_members_revision_point_uidx
    ON crease_members (revision_id, point_id);

-- Tickets gain a voided terminal state plus a frozen snapshot of the grouping and
-- originals captured at issue time (and, for voided tickets, at void time).
ALTER TABLE replacement_issues DROP CONSTRAINT replacement_issues_state_check;
ALTER TABLE replacement_issues
    ADD CONSTRAINT replacement_issues_state_check
    CHECK (state IN ('held','issued','voided'));
ALTER TABLE replacement_issues ADD COLUMN voided_at timestamptz;
ALTER TABLE replacement_issues ADD COLUMN void_reason text;
ALTER TABLE replacement_issues ADD COLUMN grouping_snapshot jsonb;
ALTER TABLE replacement_issues ADD COLUMN void_snapshot jsonb;

-- Exactly one stock return per voided ticket: makes activation retries idempotent.
CREATE TABLE issue_stock_returns (
    issue_id bigint PRIMARY KEY REFERENCES replacement_issues(id),
    desk_id bigint NOT NULL,
    edition_id bigint NOT NULL,
    copies integer NOT NULL CHECK (copies > 0),
    reason text NOT NULL,
    detail jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
